"""PostgresChangeRequests (RGB-38) on real Postgres: migration 024, RLS and the adapters.

Names fixed here: `backend/migrations/024_change_requests.sql` creates `change_requests` with,
at least, the columns `study_id`, `project_id`, `origin`, `cause`, `description`,
`recommendation`, `decision`, `options` (jsonb array), `affected_documents` (jsonb array),
`status`, `version`, `decision_date`, `decision_medium`, `decided_by`, `created_at` and
`updated_at` (the impact may be stored as the adapter likes), forced RLS through
`protect_study_table` and `REVOKE DELETE, TRUNCATE` for `rgb_app`.

`backend.app.changes.infrastructure.postgres_change_requests` with:
- `PostgresChangeRequests(conn)` implementing `ChangeRequestRepository`:
  `get_project(code, lock=False) -> ChangeProject | None`, `list(project_id)` in creation
  order, `get(project_id, change_request_id, lock=False) -> ChangeRequest | None` (None for an
  id that is not a UUID), `add(project_id, change) -> ChangeRequest` with the database id
  (raises `ProjectNotFound` when the project is not visible) and `save(change)`;
- `PostgresDeliverableDirectory(conn)` implementing `DeliverableDirectory`:
  `deliverable_ids(project_id) -> frozenset[str]`.
"""

import threading
import time
from dataclasses import replace
from datetime import date

import psycopg
import pytest

from backend.app.changes.domain.change_request import ImpactArea
from backend.app.changes.domain.errors import ProjectNotFound
from backend.app.changes.domain.ports import ChangeProject
from backend.app.changes.domain.status import ChangeStatus, DecisionMedium
from backend.app.changes.infrastructure.postgres_change_requests import (
    PostgresChangeRequests,
    PostgresDeliverableDirectory,
)
from backend.app.shared.db import study_transaction
from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations
from backend.app.study.domain.context import RequestContext, Role
from backend.tests.changes.application.support import a_change

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
CODE = "PRY-2026-001"
OTHER_CODE = "PRY-2026-002"
LINK = "https://example.test/documents/basico"


def a_context(study_id=STUDY_A):
    return RequestContext(study_id=study_id, user_id="demo-user", role=Role.PROJECT_DIRECTOR)


def a_new_change(**changes):
    return replace(a_change(), **{"id": "", "project_id": "", **changes})


@pytest.fixture
def url(schema_url):
    url, _ = schema_url
    apply_migrations(url, MIGRATIONS_DIR)
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO studies (id, name) VALUES (%s, 'A (sample)'), (%s, 'B (sample)')",
            (STUDY_A, STUDY_B),
        )
        admin.execute(
            "INSERT INTO projects (study_id, code, name, current_phase) VALUES "
            "(%s, %s, 'House (sample)', 4), (%s, %s, 'Other house (sample)', 4), "
            "(%s, 'PRY-2026-003', 'Third house (sample)', 4)",
            (STUDY_A, CODE, STUDY_B, OTHER_CODE, STUDY_A),
        )
    return url


def project_id(url, code=CODE):
    with psycopg.connect(url, autocommit=True) as admin:
        return admin.execute("SELECT id::text FROM projects WHERE code = %s", (code,)).fetchone()[0]


def rows(url, sql, params=()):
    with psycopg.connect(url, autocommit=True) as admin:
        return admin.execute(sql, params).fetchall()


def admin_execute(url, sql, params=()):
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(sql, params)


def run(url, action, study_id=STUDY_A):
    with study_transaction(url, a_context(study_id)) as conn:
        return action(PostgresChangeRequests(conn))


def add(url, code=CODE, **changes):
    return run(url, lambda repo: repo.add(project_id(url, code), a_new_change(**changes)))


def a_deliverable(url, code=CODE):
    with psycopg.connect(url, autocommit=True) as admin:
        return admin.execute(
            "INSERT INTO deliverables (study_id, project_id, name, phase, status, author, "
            "folder_link) SELECT study_id, id, 'Memoria (sample)', 4, 'draft', 'demo-user', %s "
            "FROM projects WHERE code = %s RETURNING id::text",
            (LINK, code),
        ).fetchone()[0]


class TestMigration:
    def test_the_migration_is_number_024(self):
        assert (MIGRATIONS_DIR / "024_change_requests.sql").exists()

    def test_the_table_has_forced_rls_with_a_policy(self, url):
        assert rows(url, "SELECT * FROM tables_without_rls()") == []
        assert rows(
            url,
            "SELECT relname, relforcerowsecurity FROM pg_class WHERE relname = "
            "'change_requests' AND relnamespace = current_schema()::regnamespace",
        ) == [("change_requests", True)]

    def test_the_status_is_one_of_the_lifecycle(self, url):
        add(url)

        with pytest.raises(psycopg.errors.CheckViolation):
            admin_execute(url, "UPDATE change_requests SET status = 'published'")

    def test_the_version_starts_at_1(self, url):
        with pytest.raises(psycopg.errors.CheckViolation):
            add(url, version=0)

    @pytest.mark.parametrize("column", ["origin", "cause", "description", "recommendation"])
    def test_the_required_texts_cannot_be_blank(self, url, column):
        add(url)

        with pytest.raises(psycopg.errors.CheckViolation):
            admin_execute(url, f"UPDATE change_requests SET {column} = '  '")

    @pytest.mark.parametrize("status", ["approved", "rejected", "implemented"])
    def test_a_decided_change_carries_date_medium_and_who(self, url, status):
        with pytest.raises(psycopg.errors.CheckViolation):
            add(url, status=ChangeStatus(status), version=3)

    def test_the_medium_is_one_of_the_four(self, url):
        add(url)

        with pytest.raises(psycopg.errors.CheckViolation):
            admin_execute(
                url,
                "UPDATE change_requests SET status = 'approved', version = 3, "
                "decision_date = '2026-12-15', decision_medium = 'whatsapp', "
                "decided_by = 'project-director'",
            )

    def test_a_marked_impact_area_needs_its_description(self, url):
        change = a_new_change()
        broken = replace(change, impact=replace(change.impact, design=ImpactArea(True, " ")))

        with pytest.raises(psycopg.errors.CheckViolation):
            run(url, lambda repo: repo.add(project_id(url), broken))

    @pytest.mark.parametrize("column", ["options", "affected_documents"])
    def test_options_and_documents_are_json_arrays(self, url, column):
        add(url)

        assert rows(url, f"SELECT jsonb_typeof({column}) FROM change_requests") == [("array",)]
        with pytest.raises(psycopg.errors.CheckViolation):
            admin_execute(url, f"UPDATE change_requests SET {column} = '{{}}'::jsonb")

    def test_the_change_belongs_to_a_project_of_the_same_study(self, url):
        add(url)

        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            admin_execute(url, "UPDATE change_requests SET study_id = %s", (STUDY_B,))

    def test_the_api_cannot_delete_a_change(self, url):
        saved = add(url)

        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with study_transaction(url, a_context()) as conn:
                conn.execute("DELETE FROM change_requests WHERE id = %s::uuid", (saved.id,))

        assert rows(url, "SELECT count(*) FROM change_requests") == [(1,)]


class TestProject:
    def test_returns_id_code_and_phase(self, url):
        assert run(url, lambda repo: repo.get_project(CODE)) == ChangeProject(
            project_id(url), CODE, 4
        )

    def test_unknown_code(self, url):
        assert run(url, lambda repo: repo.get_project("PRY-2026-999")) is None

    def test_another_study_does_not_see_it(self, url):
        assert run(url, lambda repo: repo.get_project(CODE), study_id=STUDY_B) is None

    def test_lock_serializes_concurrent_writers(self, url):
        order = []
        holding = threading.Event()

        def first():
            with study_transaction(url, a_context()) as conn:
                PostgresChangeRequests(conn).get_project(CODE, lock=True)
                holding.set()
                time.sleep(0.5)
                order.append("first commits")

        def second():
            holding.wait()
            with study_transaction(url, a_context()) as conn:
                PostgresChangeRequests(conn).get_project(CODE, lock=True)
                order.append("second locked")

        threads = [threading.Thread(target=first), threading.Thread(target=second)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert order == ["first commits", "second locked"]


class TestChangeRequests:
    def test_add_returns_the_database_id_and_every_field_round_trips(self, url):
        saved = add(url)

        assert saved.id
        assert saved.project_id == project_id(url)
        assert replace(saved, id="", project_id="") == a_new_change()
        assert run(url, lambda repo: repo.get(project_id(url), saved.id)) == saved

    def test_the_study_is_taken_from_the_project(self, url):
        add(url)

        assert rows(url, "SELECT study_id::text FROM change_requests") == [(STUDY_A,)]

    def test_get_a_change_of_another_project_is_none(self, url):
        saved = add(url)

        assert run(url, lambda repo: repo.get(project_id(url, "PRY-2026-003"), saved.id)) is None

    def test_get_with_an_id_that_is_not_a_uuid_is_none(self, url):
        assert run(url, lambda repo: repo.get(project_id(url), "change-request-1")) is None

    def test_list_is_empty_without_changes(self, url):
        assert run(url, lambda repo: repo.list(project_id(url))) == []

    def test_list_returns_the_changes_of_the_project_in_creation_order(self, url):
        first = add(url)
        second = add(url, origin="Otra petición (sample)")

        assert run(url, lambda repo: repo.list(project_id(url))) == [first, second]

    def test_list_does_not_mix_projects(self, url):
        add(url)

        assert run(url, lambda repo: repo.list(project_id(url, "PRY-2026-003"))) == []

    def test_save_updates_the_decision_and_the_timestamp(self, url):
        saved = add(url)
        ((first,),) = rows(url, "SELECT updated_at FROM change_requests")
        time.sleep(0.05)
        decided = replace(
            saved,
            decision="Se aprueba (sample).",
            options=("Única (sample)",),
            affected_documents=(),
            status=ChangeStatus.APPROVED,
            version=3,
            decision_date=date(2026, 12, 15),
            decision_medium=DecisionMedium.SIGNATURE,
            decided_by="project-director",
        )

        run(url, lambda repo: repo.save(decided))

        assert run(url, lambda repo: repo.get(project_id(url), saved.id)) == decided
        ((second,),) = rows(url, "SELECT updated_at FROM change_requests")
        assert second > first

    def test_save_an_unknown_change_changes_nothing(self, url):
        run(
            url,
            lambda repo: repo.save(
                a_new_change(id="00000000-0000-0000-0000-000000000000", project_id=project_id(url))
            ),
        )

        assert rows(url, "SELECT count(*) FROM change_requests") == [(0,)]

    def test_another_study_cannot_create_a_change(self, url):
        with pytest.raises(ProjectNotFound):
            run(url, lambda repo: repo.add(project_id(url), a_new_change()), study_id=STUDY_B)

        assert rows(url, "SELECT count(*) FROM change_requests") == [(0,)]

    def test_another_study_sees_nothing_and_saves_nothing(self, url):
        saved = add(url)

        assert run(url, lambda repo: repo.list(project_id(url)), study_id=STUDY_B) == []
        assert run(url, lambda repo: repo.get(project_id(url), saved.id), study_id=STUDY_B) is None
        run(
            url,
            lambda repo: repo.save(replace(saved, origin="Intruso (sample)")),
            study_id=STUDY_B,
        )
        assert rows(url, "SELECT origin FROM change_requests") == [(saved.origin,)]


class TestDeliverableDirectory:
    def directory(self, url, study_id=STUDY_A, code=CODE):
        with study_transaction(url, a_context(study_id)) as conn:
            return PostgresDeliverableDirectory(conn).deliverable_ids(project_id(url, code))

    def test_returns_the_deliverables_of_the_project(self, url):
        first = a_deliverable(url)
        second = a_deliverable(url)

        assert self.directory(url) == frozenset({first, second})

    def test_does_not_mix_projects(self, url):
        a_deliverable(url, "PRY-2026-003")

        assert self.directory(url) == frozenset()

    def test_another_study_sees_none(self, url):
        a_deliverable(url)

        assert self.directory(url, study_id=STUDY_B) == frozenset()

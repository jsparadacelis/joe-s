"""PostgresDeliverables (RGB-36) on real Postgres: migration 023, RLS and the adapter.

Names fixed here: backend.app.deliverables.infrastructure.postgres_deliverables with
PostgresDeliverables(conn):
- get_project(code, lock=False) -> DeliverableProject | None;
- list(project_id) -> list[Deliverable] ordered by creation;
- get(project_id, deliverable_id, lock=False) -> Deliverable | None;
- add(project_id, deliverable) -> Deliverable with the database id;
- save(deliverable) updates the row;
- save_version(deliverable) inserts the immutable copy of `deliverable_versions`;
- versions(deliverable_id) -> list[Deliverable] ordered by version.
"""

import threading
import time
from dataclasses import replace
from datetime import datetime, timezone

import psycopg
import pytest

from backend.app.deliverables.domain.deliverable import Deliverable, DocumentStatus
from backend.app.deliverables.domain.errors import ProjectNotFound
from backend.app.deliverables.domain.ports import DeliverableProject
from backend.app.deliverables.infrastructure.postgres_deliverables import PostgresDeliverables
from backend.app.shared.db import study_transaction
from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations
from backend.app.study.domain.context import RequestContext, Role

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
CODE = "PRY-2026-001"
OTHER_CODE = "PRY-2026-002"
NAME = "Memoria de proyecto básico (sample)"
LINK = "https://example.test/documents/basico"


def a_context(study_id=STUDY_A):
    return RequestContext(study_id=study_id, user_id="demo-user", role=Role.PROJECT_DIRECTOR)


def a_deliverable(**changes):
    deliverable = Deliverable(
        id="",
        project_id="",
        name=NAME,
        phase=4,
        status=DocumentStatus.DRAFT,
        version=1,
        author="demo-user",
        reviewer=None,
        approver=None,
        signatory=None,
        issued_at=None,
        folder_link=LINK,
    )
    return replace(deliverable, **changes)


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
            "(%s, %s, 'House (sample)', 4), (%s, %s, 'Other house (sample)', 4)",
            (STUDY_A, CODE, STUDY_B, OTHER_CODE),
        )
    return url


def project_id(url, code=CODE):
    with psycopg.connect(url, autocommit=True) as admin:
        return admin.execute("SELECT id::text FROM projects WHERE code = %s", (code,)).fetchone()[0]


def rows(url, sql, params=()):
    with psycopg.connect(url, autocommit=True) as admin:
        return admin.execute(sql, params).fetchall()


def run(url, action, study_id=STUDY_A):
    with study_transaction(url, a_context(study_id)) as conn:
        return action(PostgresDeliverables(conn))


def add(url, **changes):
    return run(url, lambda repo: repo.add(project_id(url), a_deliverable(**changes)))


def stored(url):
    return rows(
        url,
        "SELECT d.name, d.phase, d.status, d.version, d.author, d.reviewer, d.approver, "
        "d.signatory, d.issued_at, d.folder_link FROM deliverables d ORDER BY d.created_at, d.id",
    )


class TestMigration:
    def test_both_tables_have_forced_rls_with_a_policy(self, url):
        assert rows(url, "SELECT * FROM tables_without_rls()") == []
        assert rows(
            url,
            "SELECT relname, relforcerowsecurity FROM pg_class "
            "WHERE relname IN ('deliverables', 'deliverable_versions') "
            "AND relnamespace = current_schema()::regnamespace ORDER BY relname",
        ) == [("deliverable_versions", True), ("deliverables", True)]

    def test_the_status_is_one_of_the_lifecycle(self, url):
        with pytest.raises(psycopg.errors.CheckViolation):
            with psycopg.connect(url, autocommit=True) as admin:
                admin.execute(
                    "INSERT INTO deliverables (study_id, project_id, name, phase, status, "
                    "author, folder_link) SELECT study_id, id, 'x', 4, 'published', "
                    "'demo-user', %s FROM projects WHERE code = %s",
                    (LINK, CODE),
                )

    def test_the_version_starts_at_1(self, url):
        with pytest.raises(psycopg.errors.CheckViolation):
            add(url, version=0)

    @pytest.mark.parametrize(
        "link", ["ftp://example.test/a", "javascript:alert(1)", "example.test/a"]
    )
    def test_only_http_and_https_links_are_stored(self, url, link):
        with pytest.raises(psycopg.errors.CheckViolation):
            add(url, folder_link=link)

    def test_an_issued_row_carries_its_signatory_and_moment(self, url):
        with pytest.raises(psycopg.errors.CheckViolation):
            add(url, status=DocumentStatus.ISSUED)

    def test_the_deliverable_belongs_to_a_project_of_the_same_study(self, url):
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            with psycopg.connect(url, autocommit=True) as admin:
                admin.execute(
                    "INSERT INTO deliverables (study_id, project_id, name, phase, status, "
                    "author, folder_link) SELECT %s, id, 'x', 4, 'draft', 'demo-user', %s "
                    "FROM projects WHERE code = %s",
                    (STUDY_B, LINK, CODE),
                )

    def test_the_api_cannot_delete_a_deliverable(self, url):
        saved = add(url)

        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with study_transaction(url, a_context()) as conn:
                conn.execute("DELETE FROM deliverables WHERE id = %s::uuid", (saved.id,))

        assert len(stored(url)) == 1

    def test_the_api_cannot_rewrite_nor_delete_a_stored_version(self, url):
        saved = add(url)
        run(url, lambda repo: repo.save_version(replace(saved, signatory="signatory")))

        for sql in (
            "UPDATE deliverable_versions SET name = 'Other'",
            "DELETE FROM deliverable_versions",
        ):
            with pytest.raises(psycopg.Error):
                with study_transaction(url, a_context()) as conn:
                    conn.execute(sql)

        assert rows(url, "SELECT name FROM deliverable_versions") == [(NAME,)]

    def test_one_version_per_deliverable(self, url):
        saved = add(url)
        run(url, lambda repo: repo.save_version(saved))

        with pytest.raises(psycopg.errors.UniqueViolation):
            run(url, lambda repo: repo.save_version(saved))


class TestProject:
    def test_returns_id_code_and_phase(self, url):
        assert run(url, lambda repo: repo.get_project(CODE)) == DeliverableProject(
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
                PostgresDeliverables(conn).get_project(CODE, lock=True)
                holding.set()
                time.sleep(0.5)
                order.append("first commits")

        def second():
            holding.wait()
            with study_transaction(url, a_context()) as conn:
                PostgresDeliverables(conn).get_project(CODE, lock=True)
                order.append("second locked")

        threads = [threading.Thread(target=first), threading.Thread(target=second)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert order == ["first commits", "second locked"]


class TestDeliverables:
    def test_add_returns_the_database_id_and_persists_every_field(self, url):
        saved = add(url)

        assert saved.id
        assert saved.project_id == project_id(url)
        assert stored(url) == [
            (
                NAME,
                4,
                "draft",
                1,
                "demo-user",
                None,
                None,
                None,
                None,
                LINK,
            )
        ]

    def test_get_returns_the_deliverable_of_that_project(self, url):
        saved = add(url)

        assert run(url, lambda repo: repo.get(project_id(url), saved.id)) == saved

    def test_get_a_deliverable_of_another_project_is_none(self, url):
        saved = add(url)
        other = project_id(url, OTHER_CODE)

        assert run(url, lambda repo: repo.get(other, saved.id)) is None

    def test_list_is_empty_without_deliverables(self, url):
        assert run(url, lambda repo: repo.list(project_id(url))) == []

    def test_list_returns_the_deliverables_of_the_project_in_creation_order(self, url):
        first = add(url)
        second = add(url, name="Planos (sample)")

        assert run(url, lambda repo: repo.list(project_id(url))) == [first, second]

    def test_list_does_not_mix_projects(self, url):
        add(url)

        assert run(url, lambda repo: repo.list(project_id(url, OTHER_CODE))) == []

    def test_save_updates_the_row_and_the_timestamp(self, url):
        saved = add(url)
        ((first,),) = rows(url, "SELECT updated_at FROM deliverables")
        time.sleep(0.05)

        run(
            url,
            lambda repo: repo.save(
                replace(
                    saved,
                    name="Planos (sample)",
                    status=DocumentStatus.IN_REVIEW,
                    version=2,
                )
            ),
        )

        assert stored(url)[0][:4] == ("Planos (sample)", 4, "in_review", 2)
        ((second,),) = rows(url, "SELECT updated_at FROM deliverables")
        assert second > first

    def test_save_an_unknown_deliverable_changes_nothing(self, url):
        run(url, lambda repo: repo.save(a_deliverable(id="00000000-0000-0000-0000-000000000000")))

        assert stored(url) == []

    def test_another_study_cannot_create_a_deliverable(self, url):
        with pytest.raises(ProjectNotFound):
            run(url, lambda repo: repo.add(project_id(url), a_deliverable()), study_id=STUDY_B)

        assert stored(url) == []

    def test_another_study_sees_nothing_and_saves_nothing(self, url):
        saved = add(url)

        assert run(url, lambda repo: repo.list(project_id(url)), study_id=STUDY_B) == []
        assert run(url, lambda repo: repo.get(project_id(url), saved.id), study_id=STUDY_B) is None
        run(
            url,
            lambda repo: repo.save(replace(saved, name="Intruder (sample)")),
            study_id=STUDY_B,
        )
        assert stored(url)[0][0] == NAME

    def test_versions_of_another_study_are_not_visible(self, url):
        saved = add(url)
        run(url, lambda repo: repo.save_version(replace(saved, signatory="signatory")))

        assert run(url, lambda repo: repo.versions(saved.id), study_id=STUDY_B) == []


class TestVersions:
    def test_saving_a_version_keeps_an_immutable_copy(self, url):
        saved = add(url)
        issued = replace(
            saved,
            status=DocumentStatus.ISSUED,
            approver="technical-lead",
            reviewer="technical-lead",
            signatory="signatory",
            issued_at=datetime(2026, 12, 16, 9, 0, tzinfo=timezone.utc),
        )

        run(url, lambda repo: repo.save_version(issued))

        assert rows(
            url,
            "SELECT version, status, signatory, approver, name, folder_link FROM "
            "deliverable_versions",
        ) == [(1, "issued", "signatory", "technical-lead", NAME, LINK)]

    def test_versions_are_read_in_order(self, url):
        saved = add(url)
        first = replace(saved, status=DocumentStatus.ISSUED, signatory="s1")
        second = replace(saved, status=DocumentStatus.ISSUED, signatory="s2", version=2)
        run(url, lambda repo: repo.save_version(first))
        run(url, lambda repo: repo.save_version(second))

        versions = run(url, lambda repo: repo.versions(saved.id))

        assert [(v.version, v.signatory) for v in versions] == [(1, "s1"), (2, "s2")]

    def test_saving_a_version_does_not_change_the_live_row(self, url):
        saved = add(url)

        run(url, lambda repo: repo.save_version(replace(saved, status=DocumentStatus.ISSUED)))

        assert stored(url)[0][2] == "draft"

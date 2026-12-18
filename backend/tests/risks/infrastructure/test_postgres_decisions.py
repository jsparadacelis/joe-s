"""PostgresDecisions (RGB-39) on real Postgres: migration 025, RLS, immutability, adapter.

Names fixed here: `backend.app.risks.infrastructure.postgres_decisions.PostgresDecisions(conn)`:
- `get_project(code, lock=False) -> RiskProject | None`;
- `list(project_id) -> list[DecisionRecord]` ordered by `decided_on`, then creation, with
  `superseded_by` filled from the decision that replaces it;
- `get(project_id, decision_id, lock=False) -> DecisionRecord | None` (with `superseded_by`);
- `add(project_id, decision) -> DecisionRecord` with the database id (`ProjectNotFound` if the
  project is not visible).
Table `decisions` is insert-only: neither the API nor anyone rewrites or deletes a row.
"""

from dataclasses import replace
from datetime import date

import psycopg
import pytest

from backend.app.risks.domain.decision import DecisionRecord
from backend.app.risks.domain.errors import ProjectNotFound
from backend.app.risks.domain.ports import RiskProject
from backend.app.risks.infrastructure.postgres_decisions import PostgresDecisions
from backend.app.shared.db import study_transaction
from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations
from backend.app.study.domain.context import RequestContext, Role

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
CODE = "PRY-2026-001"
OTHER_CODE = "PRY-2026-002"
SUMMARY = "El cliente elige fachada ventilada (sample)"


def a_context(study_id=STUDY_A):
    return RequestContext(study_id=study_id, user_id="demo-user", role=Role.PROJECT_DIRECTOR)


def rows(url, sql, params=()):
    with psycopg.connect(url, autocommit=True) as admin:
        return admin.execute(sql, params).fetchall()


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
    ((found,),) = rows(url, "SELECT id::text FROM projects WHERE code = %s", (code,))
    return found


def a_decision(**changes):
    decision = DecisionRecord(
        id="",
        project_id="",
        summary=SUMMARY,
        decided_by="Cliente (sample)",
        decided_on=date(2026, 12, 10),
        recorded_by="demo-user",
        supersedes=None,
        superseded_by=None,
    )
    return replace(decision, **changes)


def run(url, action, study_id=STUDY_A):
    with study_transaction(url, a_context(study_id)) as conn:
        return action(PostgresDecisions(conn))


def add(url, **changes):
    return run(url, lambda repo: repo.add(project_id(url), a_decision(**changes)))


class TestMigration:
    def test_the_table_has_forced_rls_with_a_policy(self, url):
        assert rows(url, "SELECT * FROM tables_without_rls()") == []
        assert rows(
            url,
            "SELECT relforcerowsecurity FROM pg_class WHERE relname = 'decisions' "
            "AND relnamespace = current_schema()::regnamespace",
        ) == [(True,)]

    @pytest.mark.parametrize(
        "changes", [{"summary": "  "}, {"decided_by": " "}, {"recorded_by": ""}]
    )
    def test_blank_text_is_refused(self, url, changes):
        with pytest.raises(psycopg.errors.CheckViolation):
            add(url, **changes)

    @pytest.mark.parametrize(
        "sql",
        [
            "UPDATE decisions SET summary = 'Other (sample)'",
            "DELETE FROM decisions",
        ],
    )
    def test_the_api_cannot_rewrite_nor_delete_a_decision(self, url, sql):
        add(url)

        with pytest.raises(psycopg.Error):
            with study_transaction(url, a_context()) as conn:
                conn.execute(sql)

        assert rows(url, "SELECT summary FROM decisions") == [(SUMMARY,)]

    def test_not_even_the_owner_rewrites_a_decision(self, url):
        add(url)

        with pytest.raises(psycopg.Error):
            rows(url, "UPDATE decisions SET summary = 'Other (sample)'")

        assert rows(url, "SELECT summary FROM decisions") == [(SUMMARY,)]

    def test_a_decision_is_superseded_only_once(self, url):
        first = add(url)
        add(url, supersedes=first.id)

        with pytest.raises(psycopg.errors.UniqueViolation):
            add(url, supersedes=first.id)

    def test_it_supersedes_a_decision_of_the_same_study(self, url):
        foreign = run(
            url,
            lambda repo: repo.add(project_id(url, OTHER_CODE), a_decision()),
            study_id=STUDY_B,
        )

        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            add(url, supersedes=foreign.id)


class TestProject:
    def test_returns_id_code_and_phase(self, url):
        assert run(url, lambda repo: repo.get_project(CODE)) == RiskProject(
            project_id(url), CODE, 4
        )

    def test_another_study_does_not_see_it(self, url):
        assert run(url, lambda repo: repo.get_project(CODE), study_id=STUDY_B) is None


class TestDecisions:
    def test_add_returns_the_database_id_and_persists_every_field(self, url):
        saved = add(url)

        assert saved.id
        assert saved.project_id == project_id(url)
        assert rows(
            url, "SELECT summary, decided_by, decided_on, recorded_by, supersedes FROM decisions"
        ) == [(SUMMARY, "Cliente (sample)", date(2026, 12, 10), "demo-user", None)]
        assert run(url, lambda repo: repo.get(project_id(url), saved.id)) == saved

    def test_get_a_decision_of_another_project_is_none(self, url):
        saved = add(url)

        assert run(url, lambda repo: repo.get(project_id(url, OTHER_CODE), saved.id)) is None

    def test_get_shows_who_superseded_it(self, url):
        first = add(url)
        second = add(url, supersedes=first.id, decided_on=date(2026, 12, 12))

        found = run(url, lambda repo: repo.get(project_id(url), first.id, lock=True))

        assert (found.superseded_by, second.supersedes) == (second.id, first.id)

    def test_list_is_ordered_by_date_and_links_both_ways(self, url):
        later = add(url, decided_on=date(2026, 12, 14), summary="Posterior (sample)")
        earlier = add(url, decided_on=date(2026, 12, 1), summary="Anterior (sample)")
        replacement = add(url, decided_on=date(2026, 12, 15), supersedes=earlier.id)

        listed = run(url, lambda repo: repo.list(project_id(url)))

        assert [(d.id, d.supersedes, d.superseded_by) for d in listed] == [
            (earlier.id, None, replacement.id),
            (later.id, None, None),
            (replacement.id, earlier.id, None),
        ]

    def test_another_study_sees_nothing_and_cannot_add(self, url):
        add(url)

        assert run(url, lambda repo: repo.list(project_id(url)), study_id=STUDY_B) == []
        with pytest.raises(ProjectNotFound):
            run(url, lambda repo: repo.add(project_id(url), a_decision()), study_id=STUDY_B)
        assert rows(url, "SELECT count(*) FROM decisions") == [(1,)]

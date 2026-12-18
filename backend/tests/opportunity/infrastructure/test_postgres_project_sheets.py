"""Project sheet reads (RGB-17a) on real Postgres, RLS included.

Names fixed here for the Developer:
- backend.app.opportunity.infrastructure.postgres_project_sheets.PostgresProjectSheets(conn)
  implementing ProjectSheets: get_project(code) -> SheetProject | None (no lock; joins
  opportunities for client, location, project_type; name from projects; RGB-11 (C): the clock of the
  current phase through `phase_clock_joins`, never the stored `traffic_light` column);
  get_content(project_id) -> dict | None (content of the phase 1 exit deliverable).
- No migration: the sheet lives in exit_deliverables (phase 1, content jsonb).
"""

from datetime import date, datetime, timezone

import psycopg
import pytest

from backend.app.opportunity.domain.plan import ProjectType
from backend.app.opportunity.domain.project_sheet import SheetProject
from backend.app.opportunity.infrastructure.postgres_project_sheets import PostgresProjectSheets
from backend.app.shared.db import study_transaction
from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations
from backend.app.study.domain.context import RequestContext, Role

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
CODE = "PRY-2026-001"


def a_context(study_id=STUDY_A):
    return RequestContext(study_id=study_id, user_id="demo-user", role=Role.PARTNER)


@pytest.fixture
def url(schema_url):
    url, _ = schema_url
    apply_migrations(url, MIGRATIONS_DIR)
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO studies (id, name) VALUES (%s, 'A (sample)'), (%s, 'B (sample)')",
            (STUDY_A, STUDY_B),
        )
        # The stored light is kept on purpose: since RGB-11 (C) nothing may read it.
        admin.execute(
            "INSERT INTO projects (study_id, code, name, current_phase, traffic_light) VALUES "
            "(%s, %s, 'Warehouse (sample)', 1, 'amber')",
            (STUDY_A, CODE),
        )
        admin.execute(
            "INSERT INTO opportunities (study_id, project_id, client, location, project_type) "
            "SELECT study_id, id, 'Client (sample)', 'Town (sample)', 'industrial' FROM projects"
        )
    return url


def project_id(url):
    with psycopg.connect(url, autocommit=True) as admin:
        return admin.execute("SELECT id::text FROM projects WHERE code = %s", (CODE,)).fetchone()[0]


def save_content(url, phase, content):
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO exit_deliverables (study_id, project_id, phase, content) "
            "SELECT study_id, id, %s, %s::jsonb FROM projects",
            (phase, content),
        )


class TestGetProject:
    def test_returns_the_project_data_the_sheet_is_prefilled_from(self, url):
        with study_transaction(url, a_context()) as conn:
            project = PostgresProjectSheets(conn).get_project(CODE)

        assert project == SheetProject(
            id=project_id(url),
            code=CODE,
            current_phase=1,
            name="Warehouse (sample)",
            client="Client (sample)",
            location="Town (sample)",
            project_type=ProjectType.INDUSTRIAL,
            clock=None,
        )

    def test_reads_the_next_milestone_of_the_project(self, url):
        """RGB-11 (B): the sheet shows the project's milestone columns."""
        with psycopg.connect(url, autocommit=True) as admin:
            admin.execute(
                "UPDATE projects SET next_milestone = 'Review (sample)', "
                "next_milestone_on = '2026-12-10'"
            )

        with study_transaction(url, a_context()) as conn:
            project = PostgresProjectSheets(conn).get_project(CODE, lock=True)

        assert (project.next_milestone, project.next_milestone_on) == (
            "Review (sample)",
            date(2026, 12, 10),
        )

    def test_the_stored_traffic_light_is_not_read(self, url):
        with study_transaction(url, a_context()) as conn:
            project = PostgresProjectSheets(conn).get_project(CODE)

        assert not hasattr(project, "traffic_light")
        assert project.clock is None  # no plan and no entry into the phase yet

    def test_carries_the_clock_of_the_current_phase(self, url):
        entered = datetime(2026, 10, 20, 9, 0, tzinfo=timezone.utc)
        with psycopg.connect(url, autocommit=True) as admin:
            admin.execute(
                "INSERT INTO project_plans (study_id, project_id, project_type, scale, weeks, "
                "confirmed_by) SELECT study_id, id, 'industrial', 'medium', %s, 'user-1' "
                "FROM projects",
                ([2, 2, 4, 5, 8, 40, 4],),
            )
            admin.execute(
                "INSERT INTO promotions (study_id, project_id, action, from_phase, to_phase, "
                "user_id, outcome, created_at) SELECT study_id, id, 'promote', 0, 1, 'user-1', "
                "'ok', %s FROM projects",
                (entered,),
            )
            admin.execute(
                "INSERT INTO pauses (study_id, project_id, phase, reason, started_on, "
                "expected_resumption, opened_by) SELECT study_id, id, 1, 'other', '2026-10-22', "
                "'2026-11-30', 'user-1' FROM projects"
            )

        with study_transaction(url, a_context()) as conn:
            sheets = PostgresProjectSheets(conn)
            plain, locked = sheets.get_project(CODE), sheets.get_project(CODE, lock=True)

        assert plain.clock == locked.clock
        assert (plain.clock.phase, plain.clock.entered_at) == (1, entered)
        assert plain.clock.plan_weeks == (2, 2, 4, 5, 8, 40, 4)
        assert [(p.start, p.end) for p in plain.clock.pauses] == [(date(2026, 10, 22), None)]

    def test_an_unknown_code_is_none(self, url):
        with study_transaction(url, a_context()) as conn:
            assert PostgresProjectSheets(conn).get_project("PRY-2026-999") is None

    def test_another_study_does_not_see_the_project(self, url):
        with study_transaction(url, a_context(STUDY_B)) as conn:
            assert PostgresProjectSheets(conn).get_project(CODE) is None


class TestGetContent:
    def test_returns_the_content_of_the_phase_1_deliverable(self, url):
        save_content(url, 1, '{"sponsor": "Sponsor (sample)"}')

        with study_transaction(url, a_context()) as conn:
            content = PostgresProjectSheets(conn).get_content(project_id(url))

        assert content == {"sponsor": "Sponsor (sample)"}

    def test_ignores_the_deliverables_of_other_phases(self, url):
        save_content(url, 0, '{"plan": {"total": 65}}')

        with study_transaction(url, a_context()) as conn:
            assert PostgresProjectSheets(conn).get_content(project_id(url)) is None

    def test_is_none_without_a_deliverable_row(self, url):
        with study_transaction(url, a_context()) as conn:
            assert PostgresProjectSheets(conn).get_content(project_id(url)) is None

    def test_another_study_does_not_see_the_content(self, url):
        save_content(url, 1, '{"sponsor": "Sponsor (sample)"}')

        with study_transaction(url, a_context(STUDY_B)) as conn:
            assert PostgresProjectSheets(conn).get_content(project_id(url)) is None

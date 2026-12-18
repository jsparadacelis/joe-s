"""RGB-11 (slice C): the SQL fragment that reads the clock of the current phase (real Postgres).

Names fixed here for the Developer (backend/app/timing/infrastructure/phase_clock.py):
- phase_clock_joins(alias: str) -> str: the `LEFT JOIN`s to put after `FROM projects <alias>`
  (the plan, the last entry into the current phase and the pauses of the current phase). Rejects
  an alias that is not a plain SQL identifier (ValueError), like `pursued_project`.
- PHASE_CLOCK_COLUMNS: str, the comma-separated columns to add to the SELECT list (no leading
  comma), in the order `phase_clock_from_row` expects.
- phase_clock_from_row(current_phase: int, columns: Sequence) -> PhaseClock | None: `columns` are
  the values of PHASE_CLOCK_COLUMNS for one row. None without an entry into the phase or without a
  plan.
Every read stays ONE query for all the projects, under the transaction's RLS.
"""

from datetime import date, datetime, timezone

import psycopg
import pytest

from backend.app.shared.db import study_transaction
from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations
from backend.app.study.domain.context import RequestContext, Role
from backend.app.timing.domain.time_tracking import PauseReason, PauseSpan
from backend.app.timing.domain.traffic_light import PhaseClock
from backend.app.timing.infrastructure.phase_clock import (
    PHASE_CLOCK_COLUMNS,
    phase_clock_from_row,
    phase_clock_joins,
)

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
WEEKS = [2, 3, 5, 6, 8, 36, 4]


def at(day, hour=10):
    return datetime(2026, 10, day, hour, 0, tzinfo=timezone.utc)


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
    return url


def add_project(url, code, phase, study=STUDY_A):
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO projects (study_id, code, name, current_phase) VALUES (%s, %s, %s, %s)",
            (study, code, f"{code} (sample)", phase),
        )


def add_plan(url, code, weeks=WEEKS, study=STUDY_A):
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO project_plans (study_id, project_id, project_type, scale, weeks, "
            "confirmed_by) SELECT study_id, id, 'industrial', 'medium', %s, 'user-1' "
            "FROM projects WHERE code = %s AND study_id = %s",
            (weeks, code, study),
        )


def add_promotion(url, code, to_phase, created_at, outcome="ok", study=STUDY_A):
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO promotions (study_id, project_id, action, from_phase, to_phase, user_id, "
            "outcome, created_at) SELECT study_id, id, 'promote', %s, %s, 'user-1', %s, %s "
            "FROM projects WHERE code = %s AND study_id = %s",
            (to_phase - 1, to_phase, outcome, created_at, code, study),
        )


def add_decision(url, code, action, phase, created_at, study=STUDY_A):
    """A `hold` or `do_not_pursue` decision, which never moves the project."""
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO promotions (study_id, project_id, action, from_phase, user_id, outcome, "
            "reason, created_at) SELECT study_id, id, %s, %s, 'user-1', 'ok', 'Reason (sample)', "
            "%s FROM projects WHERE code = %s AND study_id = %s",
            (action, phase, created_at, code, study),
        )


def add_pause(url, code, phase, started_on, resumed_on=None, reason="client_wait", study=STUDY_A):
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO pauses (study_id, project_id, phase, reason, started_on, "
            "expected_resumption, resumed_on, opened_by, closed_by) "
            "SELECT study_id, id, %s, %s, %s, %s, %s, 'user-1', "
            "CASE WHEN %s::date IS NULL THEN NULL ELSE 'user-1' END "
            "FROM projects WHERE code = %s AND study_id = %s",
            (phase, reason, started_on, date(2026, 12, 31), resumed_on, resumed_on, code, study),
        )


def clocks(url, study=STUDY_A):
    """Every project's clock by code, read with the fragment in ONE query under RLS."""
    with study_transaction(url, a_context(study)) as conn:
        rows = conn.execute(
            f"SELECT p.code, p.current_phase, {PHASE_CLOCK_COLUMNS} FROM projects p "
            f"{phase_clock_joins('p')} ORDER BY p.code"
        ).fetchall()
    assert len({row[0] for row in rows}) == len(rows)  # the joins never duplicate a project
    return {row[0]: phase_clock_from_row(row[1], row[2:]) for row in rows}


class TestEntryIntoTheCurrentPhase:
    def test_is_the_successful_promotion_into_the_current_phase(self, url):
        add_project(url, "P-1", 3)
        add_plan(url, "P-1")
        add_promotion(url, "P-1", 3, at(5))

        clock = clocks(url)["P-1"]

        assert isinstance(clock, PhaseClock)
        assert (clock.phase, clock.entered_at) == (3, at(5))

    def test_takes_the_last_one_when_there_are_several(self, url):
        add_project(url, "P-1", 3)
        add_plan(url, "P-1")
        add_promotion(url, "P-1", 3, at(5))
        add_promotion(url, "P-1", 3, at(9))

        assert clocks(url)["P-1"].entered_at == at(9)

    def test_ignores_promotions_into_other_phases(self, url):
        add_project(url, "P-1", 4)
        add_plan(url, "P-1")
        add_promotion(url, "P-1", 3, at(5))
        add_promotion(url, "P-1", 4, at(8))
        add_promotion(url, "P-1", 5, at(20))

        assert clocks(url)["P-1"].entered_at == at(8)

    def test_ignores_rejected_attempts(self, url):
        add_project(url, "P-1", 3)
        add_plan(url, "P-1")
        add_promotion(url, "P-1", 3, at(5))
        add_promotion(url, "P-1", 3, at(12), outcome="rejected")

        assert clocks(url)["P-1"].entered_at == at(5)

    def test_ignores_hold_decisions(self, url):
        add_project(url, "P-1", 3)
        add_plan(url, "P-1")
        add_promotion(url, "P-1", 3, at(5))
        add_decision(url, "P-1", "hold", 3, at(12))

        assert clocks(url)["P-1"].entered_at == at(5)

    def test_a_project_decided_not_to_pursue_has_no_clock(self, url):
        add_project(url, "P-1", 0)
        add_decision(url, "P-1", "do_not_pursue", 0, at(5))

        assert clocks(url)["P-1"] is None

    def test_without_an_entry_there_is_no_clock(self, url):
        add_project(url, "P-1", 3)
        add_plan(url, "P-1")
        add_promotion(url, "P-1", 3, at(5), outcome="rejected")

        assert clocks(url)["P-1"] is None

    def test_an_opportunity_has_no_clock(self, url):
        add_project(url, "P-0", 0)
        add_plan(url, "P-0")

        assert clocks(url)["P-0"] is None


class TestPlan:
    def test_carries_the_seven_weeks_of_the_baseline_plan(self, url):
        add_project(url, "P-1", 3)
        add_plan(url, "P-1", weeks=[1, 2, 3, 4, 5, 6, 7])
        add_promotion(url, "P-1", 3, at(5))

        assert clocks(url)["P-1"].plan_weeks == (1, 2, 3, 4, 5, 6, 7)

    def test_without_a_plan_there_is_no_clock(self, url):
        add_project(url, "P-1", 3)
        add_promotion(url, "P-1", 3, at(5))

        assert clocks(url)["P-1"] is None


class TestPauses:
    @pytest.fixture
    def started(self, url):
        add_project(url, "P-1", 3)
        add_plan(url, "P-1")
        add_promotion(url, "P-1", 3, at(5))
        return url

    def test_without_pauses_the_tuple_is_empty(self, started):
        assert clocks(started)["P-1"].pauses == ()

    def test_carries_the_closed_and_the_open_pause_of_the_current_phase(self, started):
        add_pause(started, "P-1", 3, date(2026, 10, 7), date(2026, 10, 9), "authority_wait")
        add_pause(started, "P-1", 3, date(2026, 10, 15))

        pauses = sorted(clocks(started)["P-1"].pauses, key=lambda pause: pause.start)

        assert pauses == [
            PauseSpan(date(2026, 10, 7), date(2026, 10, 9), PauseReason.AUTHORITY_WAIT),
            PauseSpan(date(2026, 10, 15), None, PauseReason.CLIENT_WAIT),
        ]

    def test_ignores_the_pauses_of_other_phases(self, started):
        add_pause(started, "P-1", 2, date(2026, 10, 1), date(2026, 10, 3))
        add_pause(started, "P-1", 3, date(2026, 10, 7), date(2026, 10, 9))

        assert clocks(started)["P-1"].pauses == (
            PauseSpan(date(2026, 10, 7), date(2026, 10, 9), PauseReason.CLIENT_WAIT),
        )

    def test_several_pauses_and_promotions_never_duplicate_a_project(self, started):
        add_promotion(started, "P-1", 3, at(6))
        add_pause(started, "P-1", 3, date(2026, 10, 7), date(2026, 10, 9))
        add_pause(started, "P-1", 3, date(2026, 10, 10), date(2026, 10, 12))

        assert len(clocks(started)["P-1"].pauses) == 2  # `clocks` asserts one row per project


class TestEverySituationInOneQuery:
    def test_reads_all_the_projects_with_the_same_fragment(self, url):
        add_project(url, "P-0", 0)
        add_project(url, "P-1", 1)
        add_plan(url, "P-1")
        add_promotion(url, "P-1", 1, at(1))
        add_project(url, "P-3", 3)
        add_plan(url, "P-3")
        add_promotion(url, "P-3", 3, at(5))
        add_project(url, "P-4", 4)  # no plan

        found = clocks(url)

        assert found["P-0"] is None and found["P-4"] is None
        assert (found["P-1"].phase, found["P-3"].phase) == (1, 3)


class TestRowLevelSecurity:
    def test_another_study_sees_neither_plans_nor_promotions_nor_pauses(self, url):
        add_project(url, "P-1", 3)
        add_plan(url, "P-1")
        add_promotion(url, "P-1", 3, at(5))
        add_pause(url, "P-1", 3, date(2026, 10, 7))

        assert clocks(url, STUDY_B) == {}

    def test_the_same_code_in_another_study_keeps_its_own_data(self, url):
        add_project(url, "P-1", 3)
        add_plan(url, "P-1", weeks=[1, 1, 1, 1, 1, 1, 1])
        add_promotion(url, "P-1", 3, at(5))
        add_pause(url, "P-1", 3, date(2026, 10, 7))
        add_project(url, "P-1", 3, STUDY_B)
        add_plan(url, "P-1", weeks=[9, 9, 9, 9, 9, 9, 9], study=STUDY_B)
        add_promotion(url, "P-1", 3, at(20), study=STUDY_B)

        a, b = clocks(url)["P-1"], clocks(url, STUDY_B)["P-1"]

        assert (a.entered_at, a.plan_weeks[0], len(a.pauses)) == (at(5), 1, 1)
        assert (b.entered_at, b.plan_weeks[0], len(b.pauses)) == (at(20), 9, 0)


class TestJoinsAlias:
    @pytest.mark.parametrize("alias", ["p; DROP TABLE projects", "p x", "", "1p", "p."])
    def test_rejects_an_alias_that_is_not_a_plain_identifier(self, alias):
        with pytest.raises(ValueError):
            phase_clock_joins(alias)

    def test_builds_the_fragment_for_another_alias(self):
        assert "proj" in phase_clock_joins("proj")

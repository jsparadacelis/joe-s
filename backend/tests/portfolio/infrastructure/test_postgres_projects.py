"""Portfolio reads on real Postgres, isolated by RLS."""

from datetime import date, datetime, timezone

import psycopg
import pytest

from backend.app.portfolio.infrastructure.postgres_projects import PostgresProjects
from backend.app.shared.db import study_transaction
from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations
from backend.app.study.domain.context import RequestContext, Role

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"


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
        admin.execute(
            "INSERT INTO projects (study_id, code, name, current_phase, paused, traffic_light, "
            "next_milestone, responsible_id, updated_at) VALUES "
            "(%s, 'PRY-2026-002', 'Second (sample)', 3, true, 'red', 'Review (sample)', "
            "'Owner (sample)', '2026-10-01T10:00:00+00'), "
            "(%s, 'PRY-2026-001', 'First (sample)', 0, false, NULL, NULL, NULL, now()), "
            "(%s, 'PRY-2026-001', 'Other studio (sample)', 1, false, NULL, NULL, NULL, now())",
            (STUDY_A, STUDY_A, STUDY_B),
        )
    return url


def test_lists_only_the_projects_of_the_study(url):
    with study_transaction(url, a_context(STUDY_A)) as conn:
        records = PostgresProjects(conn).list_projects()

    assert sorted(r.name for r in records) == ["First (sample)", "Second (sample)"]


def test_maps_every_column(url):
    with study_transaction(url, a_context(STUDY_A)) as conn:
        record = PostgresProjects(conn).find("PRY-2026-002")

    assert record.current_phase == 3
    assert record.paused is True
    # RGB-11 (C): the stored column is no longer read; the light is calculated from `clock`.
    assert not hasattr(record, "traffic_light")
    assert record.next_milestone == "Review (sample)"
    assert record.responsible_id == "Owner (sample)"
    assert record.updated_at == datetime(2026, 10, 1, 10, 0, tzinfo=timezone.utc)


def test_a_code_of_another_study_is_not_found(url):
    with study_transaction(url, a_context(STUDY_B)) as conn:
        reader = PostgresProjects(conn)

        assert reader.find("PRY-2026-002") is None
        assert reader.find("PRY-2026-001").name == "Other studio (sample)"


def test_unknown_code_is_none(url):
    with study_transaction(url, a_context(STUDY_A)) as conn:
        assert PostgresProjects(conn).find("PRY-2099-001") is None


def _open_pause(admin, reason, expected, resumed_on=None):
    admin.execute(
        "INSERT INTO pauses (study_id, project_id, phase, reason, started_on, "
        "expected_resumption, resumed_on, opened_by, closed_by) "
        "SELECT study_id, id, 3, %s, '2026-09-01', %s, %s, 'x', "
        "CASE WHEN %s::date IS NULL THEN NULL ELSE 'x' END "
        "FROM projects WHERE code = 'PRY-2026-002' AND study_id = %s",
        (reason, expected, resumed_on, resumed_on, STUDY_A),
    )


def test_exposes_the_open_pause_only(url):
    with psycopg.connect(url, autocommit=True) as admin:
        _open_pause(admin, "other", "2026-09-10", "2026-09-05")
        _open_pause(admin, "client_wait", "2026-10-20")

    with study_transaction(url, a_context(STUDY_A)) as conn:
        records = {r.code: r for r in PostgresProjects(conn).list_projects()}
        found = PostgresProjects(conn).find("PRY-2026-002")

    assert records["PRY-2026-002"].pause_reason == "client_wait"
    assert records["PRY-2026-002"].pause_expected_resumption == date(2026, 10, 20)
    assert records["PRY-2026-001"].pause_reason is None
    assert len(records) == 2  # the join never duplicates a project
    assert found.pause_reason == "client_wait"


def test_another_studio_does_not_see_the_pause(url):
    with psycopg.connect(url, autocommit=True) as admin:
        _open_pause(admin, "client_wait", "2026-10-20")

    with study_transaction(url, a_context(STUDY_B)) as conn:
        records = PostgresProjects(conn).list_projects()

    assert [r.pause_reason for r in records] == [None]


def test_project_type_is_none_without_an_opportunity(url):
    with study_transaction(url, a_context(STUDY_A)) as conn:
        record = PostgresProjects(conn).find("PRY-2026-002")

    assert record.project_type is None


def test_project_type_comes_from_the_opportunity(url):
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO opportunities (study_id, project_id, client, location, project_type) "
            "SELECT study_id, id, 'Client (sample)', 'Town (sample)', 'industrial' "
            "FROM projects WHERE code = 'PRY-2026-002'"
        )

    with study_transaction(url, a_context(STUDY_A)) as conn:
        record = PostgresProjects(conn).find("PRY-2026-002")

    assert record.project_type == "industrial"


# ---- RGB-11 (slice A): which projects, and the last activity of each ----


def _add_project(admin, code, phase, study=STUDY_A):
    admin.execute(
        "INSERT INTO projects (study_id, code, name, current_phase) VALUES (%s, %s, %s, %s)",
        (study, code, f"{code} (sample)", phase),
    )


def _decide(admin, code, action="do_not_pursue", outcome="ok"):
    admin.execute(
        "INSERT INTO promotions (study_id, project_id, action, from_phase, user_id, outcome, "
        "reason) SELECT study_id, id, %s, 0, 'user-1', %s, 'Reason (sample)' "
        "FROM projects WHERE code = %s AND study_id = %s",
        (action, outcome, code, STUDY_A),
    )


def _audit(admin, entity_id, created_at, outcome="ok", entity="project", study=STUDY_A):
    # The database stamps every event with its own clock; the test owner switches that trigger
    # off for a moment to place events in the past.
    admin.execute("ALTER TABLE audit_events DISABLE TRIGGER audit_events_set_created_at")
    try:
        admin.execute(
            "INSERT INTO audit_events (study_id, user_id, entity, entity_id, action, outcome, "
            "created_at) VALUES (%s, 'user-1', %s, %s, 'update', %s, %s)",
            (study, entity, entity_id, outcome, created_at),
        )
    finally:
        admin.execute("ALTER TABLE audit_events ENABLE TRIGGER audit_events_set_created_at")


def _codes(url, study=STUDY_A):
    with study_transaction(url, a_context(study)) as conn:
        return sorted(r.code for r in PostgresProjects(conn).list_projects())


def test_a_project_the_study_decided_not_to_pursue_is_left_out(url):
    with psycopg.connect(url, autocommit=True) as admin:
        _decide(admin, "PRY-2026-001")

    assert _codes(url) == ["PRY-2026-002"]


def test_a_discarded_project_can_still_be_opened_by_its_code(url):
    with psycopg.connect(url, autocommit=True) as admin:
        _decide(admin, "PRY-2026-001")

    with study_transaction(url, a_context(STUDY_A)) as conn:
        assert PostgresProjects(conn).find("PRY-2026-001").name == "First (sample)"


def test_a_discarded_project_carries_the_reason_of_the_decision(url):
    """RGB-16 audit fix: the project detail says it is discarded and why."""
    with psycopg.connect(url, autocommit=True) as admin:
        _decide(admin, "PRY-2026-001")

    with study_transaction(url, a_context(STUDY_A)) as conn:
        discarded = PostgresProjects(conn).find("PRY-2026-001")
        pursued = PostgresProjects(conn).find("PRY-2026-002")

    assert (discarded.discarded, discarded.discard_reason) == (True, "Reason (sample)")
    assert (pursued.discarded, pursued.discard_reason) == (False, None)


def test_an_old_discard_is_not_exposed_once_the_project_is_promoted(url):
    with psycopg.connect(url, autocommit=True) as admin:
        _decide(admin, "PRY-2026-001")
        admin.execute("UPDATE projects SET current_phase = 1 WHERE code = 'PRY-2026-001'")

    with study_transaction(url, a_context(STUDY_A)) as conn:
        record = PostgresProjects(conn).find("PRY-2026-001")

    assert (record.discarded, record.discard_reason) == (False, None)


def test_a_rejected_decision_or_a_hold_does_not_leave_the_project_out(url):
    with psycopg.connect(url, autocommit=True) as admin:
        _decide(admin, "PRY-2026-001", outcome="rejected")
        _decide(admin, "PRY-2026-001", action="hold")

    assert _codes(url) == ["PRY-2026-001", "PRY-2026-002"]


def test_a_scoring_that_recommends_not_pursuing_does_not_leave_the_project_out(url):
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO opportunity_scorings (study_id, project_id, version, ratings, weights, "
            "threshold, score, recommendation, scored_by) "
            "SELECT study_id, id, 1, '{}', '{}', 60, 20, 'do_not_pursue', 'user-1' "
            "FROM projects WHERE code = 'PRY-2026-001' AND study_id = %s",
            (STUDY_A,),
        )

    assert _codes(url) == ["PRY-2026-001", "PRY-2026-002"]


def test_closing_projects_are_left_out_of_the_portfolio_but_can_still_be_opened(url):
    with psycopg.connect(url, autocommit=True) as admin:
        _add_project(admin, "PRY-2026-007", 7)

    with study_transaction(url, a_context(STUDY_A)) as conn:
        found = PostgresProjects(conn).find("PRY-2026-007")

    assert "PRY-2026-007" not in _codes(url)
    assert found is not None and found.current_phase == 7


def test_another_study_decision_does_not_hide_a_project(url):
    with psycopg.connect(url, autocommit=True) as admin:
        _decide(admin, "PRY-2026-001")

    assert _codes(url, STUDY_B) == ["PRY-2026-001"]


def test_without_audit_events_the_last_audited_date_is_none(url):
    with study_transaction(url, a_context(STUDY_A)) as conn:
        records = PostgresProjects(conn).list_projects()

    assert [r.last_audited_at for r in records] == [None, None]


def test_the_last_audited_date_is_the_latest_successful_event_of_any_entity(url):
    with psycopg.connect(url, autocommit=True) as admin:
        _audit(admin, "PRY-2026-002", "2026-10-05T10:00:00+00", entity="project")
        _audit(admin, "PRY-2026-002", "2026-10-12T10:00:00+00", entity="sheet")
        _audit(admin, "PRY-2026-002", "2026-10-20T10:00:00+00", outcome="rejected")
        _audit(admin, "PRY-2026-001", "2026-10-22T10:00:00+00")
        _audit(admin, "PRY-2026-002", "2026-10-23T10:00:00+00", study=STUDY_B)

    with study_transaction(url, a_context(STUDY_A)) as conn:
        records = {r.code: r for r in PostgresProjects(conn).list_projects()}

    assert records["PRY-2026-002"].last_audited_at == datetime(
        2026, 10, 12, 10, 0, tzinfo=timezone.utc
    )
    assert records["PRY-2026-001"].last_audited_at == datetime(
        2026, 10, 22, 10, 0, tzinfo=timezone.utc
    )
    assert len(records) == 2  # the audit join never duplicates a project


def test_events_of_another_study_with_the_same_code_are_not_seen(url):
    with psycopg.connect(url, autocommit=True) as admin:
        _audit(admin, "PRY-2026-001", "2026-10-23T10:00:00+00", study=STUDY_A)

    with study_transaction(url, a_context(STUDY_B)) as conn:
        records = PostgresProjects(conn).list_projects()

    assert [r.last_audited_at for r in records] == [None]


def test_maps_the_date_of_the_next_milestone(url):
    """RGB-11 (B): `next_milestone_on` reaches the record; None while the project has none."""
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "UPDATE projects SET next_milestone_on = '2026-10-30' WHERE code = 'PRY-2026-002'"
        )

    with study_transaction(url, a_context(STUDY_A)) as conn:
        reader = PostgresProjects(conn)
        dated, undated = reader.find("PRY-2026-002"), reader.find("PRY-2026-001")

    assert dated.next_milestone_on == date(2026, 10, 30)
    assert undated.next_milestone_on is None


# ---- RGB-11 (slice C): the clock of the current phase, in the same single query ----


def _start_clock(admin, code, phase, entered_at, study=STUDY_A, weeks=(2, 3, 5, 6, 8, 36, 4)):
    admin.execute(
        "INSERT INTO project_plans (study_id, project_id, project_type, scale, weeks, "
        "confirmed_by) SELECT study_id, id, 'industrial', 'medium', %s, 'user-1' "
        "FROM projects WHERE code = %s AND study_id = %s",
        (list(weeks), code, study),
    )
    admin.execute(
        "INSERT INTO promotions (study_id, project_id, action, from_phase, to_phase, user_id, "
        "outcome, created_at) SELECT study_id, id, 'promote', %s, %s, 'user-1', 'ok', %s "
        "FROM projects WHERE code = %s AND study_id = %s",
        (phase - 1, phase, entered_at, code, study),
    )


class _CountingConnection:
    def __init__(self, conn):
        self._conn = conn
        self.statements = []

    def execute(self, query, *args, **kwargs):
        self.statements.append(query)
        return self._conn.execute(query, *args, **kwargs)


def test_a_project_with_plan_and_entry_carries_its_clock_with_the_pauses_of_the_phase(url):
    entered = datetime(2026, 10, 2, 9, 0, tzinfo=timezone.utc)
    with psycopg.connect(url, autocommit=True) as admin:
        _start_clock(admin, "PRY-2026-002", 3, entered)
        _open_pause(admin, "client_wait", "2026-10-20")  # opened in phase 3, the current one

    with study_transaction(url, a_context(STUDY_A)) as conn:
        record = PostgresProjects(conn).find("PRY-2026-002")

    assert record.clock.phase == 3
    assert record.clock.entered_at == entered
    assert record.clock.plan_weeks == (2, 3, 5, 6, 8, 36, 4)
    assert [(p.start, p.end) for p in record.clock.pauses] == [(date(2026, 9, 1), None)]


def test_a_project_without_a_plan_or_an_entry_has_no_clock(url):
    with study_transaction(url, a_context(STUDY_A)) as conn:
        records = {r.code: r for r in PostgresProjects(conn).list_projects()}

    assert records["PRY-2026-002"].clock is None  # phase 3 but never started through a plan
    assert records["PRY-2026-001"].clock is None  # an opportunity


def test_list_and_find_agree_on_the_clock(url):
    with psycopg.connect(url, autocommit=True) as admin:
        _start_clock(admin, "PRY-2026-002", 3, datetime(2026, 10, 2, 9, 0, tzinfo=timezone.utc))

    with study_transaction(url, a_context(STUDY_A)) as conn:
        reader = PostgresProjects(conn)
        listed = {r.code: r for r in reader.list_projects()}["PRY-2026-002"]
        found = reader.find("PRY-2026-002")

    assert listed.clock == found.clock and listed.clock is not None


def test_the_whole_portfolio_with_its_clocks_is_one_query(url):
    with psycopg.connect(url, autocommit=True) as admin:
        _start_clock(admin, "PRY-2026-002", 3, datetime(2026, 10, 2, 9, 0, tzinfo=timezone.utc))
        _add_project(admin, "PRY-2026-003", 1)
        _start_clock(admin, "PRY-2026-003", 1, datetime(2026, 10, 3, 9, 0, tzinfo=timezone.utc))

    with study_transaction(url, a_context(STUDY_A)) as conn:
        counting = _CountingConnection(conn)
        records = PostgresProjects(counting).list_projects()

    assert len(records) == 3
    assert len(counting.statements) == 1


def test_another_studio_does_not_see_the_plan_or_the_entry_of_a_project(url):
    with psycopg.connect(url, autocommit=True) as admin:
        _start_clock(admin, "PRY-2026-002", 3, datetime(2026, 10, 2, 9, 0, tzinfo=timezone.utc))

    with study_transaction(url, a_context(STUDY_B)) as conn:
        records = PostgresProjects(conn).list_projects()

    assert [r.clock for r in records] == [None]

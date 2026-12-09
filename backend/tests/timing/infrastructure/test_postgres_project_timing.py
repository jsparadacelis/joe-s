"""The timing reader on real Postgres: plan, promotions and pauses of one project, under RLS."""

from datetime import date, datetime, timezone

import psycopg
import pytest

from backend.app.shared.db import study_transaction
from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations
from backend.app.study.domain.context import RequestContext, Role
from backend.app.timing.domain.time_tracking import PauseReason
from backend.app.timing.infrastructure.postgres_project_timing import PostgresProjectTiming

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
PROJECT_A = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
PROJECT_B = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"
CODE = "PRY-2026-001"
WEEKS = [2, 3, 5, 6, 8, 36, 4]


def moment(month, day, hour=10):
    return datetime(2026, month, day, hour, tzinfo=timezone.utc)


def promote(admin, project, study, to_phase, at, outcome="ok", action="promote"):
    admin.execute(
        "INSERT INTO promotions (study_id, project_id, action, from_phase, to_phase, user_id, "
        "outcome, created_at, reason) VALUES (%s, %s, %s, %s, %s, 'user-1', %s, %s, %s)",
        (
            study,
            project,
            action,
            to_phase - 1,
            to_phase if action == "promote" else None,
            outcome,
            at,
            None if action == "promote" else "sample reason",
        ),
    )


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
            "INSERT INTO projects (id, study_id, code, name, current_phase, paused) VALUES "
            "(%s, %s, %s, 'House (sample)', 2, true), "
            "(%s, %s, %s, 'Other studio (sample)', 3, false)",
            (PROJECT_A, STUDY_A, CODE, PROJECT_B, STUDY_B, CODE),
        )
        for project, study in ((PROJECT_A, STUDY_A), (PROJECT_B, STUDY_B)):
            admin.execute(
                "INSERT INTO project_plans (study_id, project_id, project_type, scale, weeks, "
                "confirmed_by) VALUES (%s, %s, 'industrial', 'medium', %s, 'user-1')",
                (study, project, WEEKS if study == STUDY_A else [9] * 7),
            )
        promote(admin, PROJECT_A, STUDY_A, 1, moment(10, 1))
        promote(admin, PROJECT_A, STUDY_A, 2, moment(10, 20))
        # Neither a rejected attempt nor a hold is an entry into a phase.
        promote(admin, PROJECT_A, STUDY_A, 3, moment(11, 1), outcome="rejected")
        promote(admin, PROJECT_A, STUDY_A, 3, moment(11, 2), action="hold")
        promote(admin, PROJECT_B, STUDY_B, 3, moment(9, 1))
        admin.execute(
            "INSERT INTO pauses (study_id, project_id, phase, reason, started_on, "
            "expected_resumption, resumed_on, opened_by, closed_by) VALUES "
            "(%s, %s, 1, 'other', '2026-10-05', '2026-10-08', '2026-10-09', 'u', 'u'), "
            "(%s, %s, 2, 'client_wait', '2026-11-20', '2026-12-20', NULL, 'u', NULL), "
            "(%s, %s, 3, 'authority_wait', '2026-09-05', '2026-09-08', '2026-09-09', 'u', 'u')",
            (STUDY_A, PROJECT_A, STUDY_A, PROJECT_A, STUDY_B, PROJECT_B),
        )
        admin.execute(
            "INSERT INTO projects (study_id, code, name, current_phase) "
            "VALUES (%s, 'PRY-2026-002', 'Opportunity (sample)', 0)",
            (STUDY_A,),
        )
    return url


def find(url, code, study=STUDY_A):
    context = RequestContext(study_id=study, user_id="demo-user", role=Role.PARTNER)
    with study_transaction(url, context) as conn:
        return PostgresProjectTiming(conn).find(code)


def test_reads_the_plan_the_entries_and_the_pauses_of_the_project(url):
    record = find(url, CODE)

    assert (record.code, record.current_phase) == (CODE, 2)
    assert record.plan_weeks == tuple(WEEKS)
    assert record.phase_entries == ((1, moment(10, 1)), (2, moment(10, 20)))
    assert [(p.phase, p.reason, p.started_on, p.resumed_on) for p in record.pauses] == [
        (2, PauseReason.CLIENT_WAIT, date(2026, 11, 20), None),
        (1, PauseReason.OTHER, date(2026, 10, 5), date(2026, 10, 9)),
    ]


def test_an_opportunity_has_no_plan_and_no_entries(url):
    record = find(url, "PRY-2026-002")

    assert (record.current_phase, record.plan_weeks, record.phase_entries, record.pauses) == (
        0,
        None,
        (),
        (),
    )


def test_an_unknown_code_is_none(url):
    assert find(url, "PRY-2099-999") is None


def test_another_study_only_sees_its_own_project_with_the_same_code(url):
    record = find(url, CODE, study=STUDY_B)

    assert record.current_phase == 3
    assert record.plan_weeks == (9,) * 7
    assert record.phase_entries == ((3, moment(9, 1)),)
    assert [p.phase for p in record.pauses] == [3]


def test_a_study_without_the_project_does_not_see_it(url):
    assert find(url, "PRY-2026-002", study=STUDY_B) is None

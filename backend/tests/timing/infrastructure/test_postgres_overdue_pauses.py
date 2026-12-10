"""Overdue open pauses on real Postgres: the date cut, the project data, RLS, and the notices
use case with the real team assignments."""

from datetime import date, datetime, timezone

import psycopg
import pytest

from backend.app.shared.db import study_transaction
from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations
from backend.app.study.domain.context import RequestContext, Role
from backend.app.timing.application.overdue_notices import OverdueNotices
from backend.app.timing.domain.time_tracking import PauseReason
from backend.app.timing.infrastructure.postgres_pauses import PostgresPauses
from backend.app.to_promote.infrastructure.postgres_role_directory import PostgresRoleDirectory

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
TODAY = date(2026, 12, 10)
NOW = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


def a_context(study_id=STUDY_A, user_id="user-1", role=Role.PARTNER):
    return RequestContext(study_id=study_id, user_id=user_id, role=role)


def add_project(admin, study, code, phase=3):
    admin.execute(
        "INSERT INTO projects (study_id, code, name, current_phase, paused) "
        "VALUES (%s, %s, %s, %s, true)",
        (study, code, f"{code} (sample)", phase),
    )


def add_pause(admin, study, code, expected, resumed_on=None, reason="client_wait", phase=3):
    admin.execute(
        "INSERT INTO pauses (study_id, project_id, phase, reason, started_on, "
        "expected_resumption, resumed_on, opened_by, closed_by) "
        "SELECT study_id, id, %s, %s, '2026-11-01', %s, %s, 'user-1', %s FROM projects "
        "WHERE code = %s AND study_id = %s",
        (
            phase,
            reason,
            expected,
            resumed_on,
            None if resumed_on is None else "user-1",
            code,
            study,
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
        for code in ("P-LATE", "P-YESTERDAY", "P-TODAY", "P-LATER", "P-RESUMED"):
            add_project(admin, STUDY_A, code)
        add_project(admin, STUDY_A, "P-PHASE5", phase=5)
        add_project(admin, STUDY_B, "P-OTHER-STUDIO")
        add_pause(admin, STUDY_A, "P-LATE", "2026-12-01", reason="authority_wait")
        add_pause(admin, STUDY_A, "P-YESTERDAY", "2026-12-09")
        add_pause(admin, STUDY_A, "P-TODAY", "2026-12-10")
        add_pause(admin, STUDY_A, "P-LATER", "2026-12-20")
        add_pause(admin, STUDY_A, "P-RESUMED", "2026-11-20", resumed_on="2026-11-25")
        add_pause(admin, STUDY_A, "P-PHASE5", "2026-12-05", phase=4)
        add_pause(admin, STUDY_B, "P-OTHER-STUDIO", "2026-11-01")
    return url


def overdue(url, context=None, today=TODAY):
    context = context or a_context()
    with study_transaction(url, context) as conn:
        return PostgresPauses(conn).list_overdue(today)


def test_only_open_pauses_with_the_expected_date_before_today_are_listed(url):
    codes = sorted(p.project_code for p in overdue(url))

    assert codes == ["P-LATE", "P-PHASE5", "P-YESTERDAY"]


def test_each_one_carries_the_project_code_name_current_phase_and_the_pause(url):
    found = {p.project_code: p for p in overdue(url)}

    late = found["P-LATE"]
    assert late.project_name == "P-LATE (sample)"
    assert late.phase == 3
    assert late.pause.reason is PauseReason.AUTHORITY_WAIT
    assert late.pause.expected_resumption == date(2026, 12, 1)
    assert late.pause.is_open
    assert late.pause.project_id == late.project_id
    assert found["P-PHASE5"].phase == 5


def test_the_cut_moves_with_the_day_asked_for(url):
    codes = sorted(p.project_code for p in overdue(url, today=date(2026, 12, 11)))

    assert codes == ["P-LATE", "P-PHASE5", "P-TODAY", "P-YESTERDAY"]


def test_rls_keeps_each_studio_to_its_own_pauses(url):
    assert [p.project_code for p in overdue(url, a_context(STUDY_B))] == ["P-OTHER-STUDIO"]


@pytest.fixture
def team(url):
    """user-pd directs P-LATE only; user-arch is an architect of P-YESTERDAY."""
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO study_members (study_id, email, role, status, user_id, invited_by) "
            "VALUES (%s, 'pd@example.com', 'project_director', 'active', 'user-pd', 'x'), "
            "(%s, 'arch@example.com', 'architect', 'active', 'user-arch', 'x')",
            (STUDY_A, STUDY_A),
        )
        for code, email, role in (
            ("P-LATE", "pd@example.com", "project_director"),
            ("P-YESTERDAY", "pd@example.com", "architect"),
            ("P-YESTERDAY", "arch@example.com", "architect"),
        ):
            admin.execute(
                "INSERT INTO project_members (study_id, project_id, member_id, role, assigned_by)"
                " SELECT p.study_id, p.id, m.id, %s, 'x' FROM projects p, study_members m "
                "WHERE p.code = %s AND p.study_id = %s AND m.email = %s",
                (role, code, STUDY_A, email),
            )
    return url


def notices(url, context):
    with study_transaction(url, context) as conn:
        use_case = OverdueNotices(
            PostgresPauses(conn), PostgresRoleDirectory(conn), clock=lambda: NOW
        )
        return use_case.execute(context)


def test_management_sees_every_overdue_pause_most_overdue_first(team):
    answer = notices(team, a_context(role=Role.DIRECTOR))

    assert [(n.project_code, n.days_overdue) for n in answer.notices] == [
        ("P-LATE", 9),
        ("P-PHASE5", 5),
        ("P-YESTERDAY", 1),
    ]


def test_a_project_director_sees_only_the_project_they_direct(team):
    answer = notices(team, a_context(user_id="user-pd", role=Role.PROJECT_DIRECTOR))

    assert [n.project_code for n in answer.notices] == ["P-LATE"]


def test_an_assigned_architect_sees_nothing(team):
    answer = notices(team, a_context(user_id="user-arch", role=Role.ARCHITECT))

    assert answer.count == 0


def test_reading_the_notices_writes_nothing(team):
    def snapshot():
        with psycopg.connect(team) as admin:
            return [
                admin.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()
                for table in ("pauses", "projects", "audit_events")
            ]

    before = snapshot()

    notices(team, a_context(role=Role.PARTNER))

    assert snapshot() == before

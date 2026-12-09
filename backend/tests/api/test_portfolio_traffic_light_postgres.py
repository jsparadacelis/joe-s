"""RGB-11 (slice C): the portfolio calculates weeks and traffic light on real Postgres, with RLS."""

from datetime import datetime, timedelta, timezone

import psycopg
import pytest
from fastapi.testclient import TestClient

from backend.app.api.dependencies import get_settings
from backend.app.api.main import create_app
from backend.app.shared.config import Settings
from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
WEEKS = [2, 3, 5, 6, 8, 36, 4]


def days_ago(days):
    return datetime.now(timezone.utc) - timedelta(days=days)


def add_started_project(admin, code, phase, entered_days_ago, *, study=STUDY_A, plan=True):
    admin.execute(
        "INSERT INTO projects (study_id, code, name, current_phase, responsible_id, "
        "next_milestone) VALUES (%s, %s, %s, %s, 'Owner (sample)', 'Review (sample)')",
        (study, code, f"{code} (sample)", phase),
    )
    if plan:
        admin.execute(
            "INSERT INTO project_plans (study_id, project_id, project_type, scale, weeks, "
            "confirmed_by) SELECT study_id, id, 'industrial', 'medium', %s, 'user-1' "
            "FROM projects WHERE code = %s AND study_id = %s",
            (WEEKS, code, study),
        )
    admin.execute(
        "INSERT INTO promotions (study_id, project_id, action, from_phase, to_phase, user_id, "
        "outcome, created_at) SELECT study_id, id, 'promote', %s, %s, 'user-1', 'ok', %s "
        "FROM projects WHERE code = %s AND study_id = %s",
        (phase - 1, phase, days_ago(entered_days_ago), code, study),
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
        add_started_project(admin, "PRY-2026-001", 3, 10)
        add_started_project(admin, "PRY-2026-002", 3, 30)
        add_started_project(admin, "PRY-2026-003", 3, 45)
        add_started_project(admin, "PRY-2026-004", 3, 45, plan=False)
        admin.execute(
            "INSERT INTO projects (study_id, code, name, current_phase) "
            "VALUES (%s, 'PRY-2026-005', 'Opportunity (sample)', 0)",
            (STUDY_A,),
        )
    return url


def portfolio(url, study=STUDY_A):
    settings = Settings(_env_file=None, database_url=url, dev_study_id=study, dev_role="partner")
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    projects = TestClient(app).get("/api/portfolio").json()["projects"]
    return {p["code"]: p for p in projects}


def test_a_project_shows_the_weeks_of_its_phase_and_the_calculated_light(url):
    entries = portfolio(url)

    assert entries["PRY-2026-001"]["phase_weeks"] == {"active": 1.4, "planned": 5}
    assert (entries["PRY-2026-001"]["status"], entries["PRY-2026-001"]["traffic_light"]) == (
        "green",
        "green",
    )
    assert entries["PRY-2026-002"]["phase_weeks"] == {"active": 4.3, "planned": 5}
    assert entries["PRY-2026-002"]["traffic_light"] == "amber"
    assert entries["PRY-2026-003"]["phase_weeks"] == {"active": 6.4, "planned": 5}
    assert entries["PRY-2026-003"]["traffic_light"] == "red"


def test_the_calculated_light_makes_the_project_active(url):
    entries = portfolio(url)

    assert [entries[c]["active"] for c in ("PRY-2026-001", "PRY-2026-002", "PRY-2026-003")] == [
        True
    ] * 3


def test_a_started_project_without_a_plan_is_unknown_and_not_active(url):
    entry = portfolio(url)["PRY-2026-004"]

    assert entry["status"] == "unknown"
    assert (entry["phase_weeks"], entry["traffic_light"], entry["active"]) == (None, None, False)


def test_an_opportunity_has_no_weeks_and_no_light(url):
    entry = portfolio(url)["PRY-2026-005"]

    assert (entry["status"], entry["phase_weeks"], entry["traffic_light"]) == (
        "no_plan",
        None,
        None,
    )


def today():
    return datetime.now(timezone.utc).date()


def test_a_paused_project_keeps_its_light_with_the_weeks_frozen(url):
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "UPDATE projects SET paused = true WHERE code = 'PRY-2026-002' AND study_id = %s",
            (STUDY_A,),
        )
        admin.execute(
            "INSERT INTO pauses (study_id, project_id, phase, reason, started_on, "
            "expected_resumption, opened_by) SELECT study_id, id, 3, 'other', %s, %s, 'user-1' "
            "FROM projects WHERE code = 'PRY-2026-002' AND study_id = %s",
            (today() - timedelta(days=10), today() + timedelta(days=10), STUDY_A),
        )

    entry = portfolio(url)["PRY-2026-002"]

    assert entry["status"] == "paused"
    assert entry["phase_weeks"] == {"active": 2.9, "planned": 5}  # 20 active days of 30
    assert entry["traffic_light"] == "green"


def test_a_pause_of_another_phase_does_not_stop_the_clock(url):
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO pauses (study_id, project_id, phase, reason, started_on, "
            "expected_resumption, resumed_on, opened_by, closed_by) SELECT study_id, id, 2, "
            "'other', %s, %s, %s, 'user-1', 'user-1' FROM projects "
            "WHERE code = 'PRY-2026-001' AND study_id = %s",
            (
                today() - timedelta(days=9),
                today() - timedelta(days=5),
                today() - timedelta(days=5),
                STUDY_A,
            ),
        )

    assert portfolio(url)["PRY-2026-001"]["phase_weeks"] == {"active": 1.4, "planned": 5}


def test_another_study_sees_nothing_of_the_plans_promotions_or_pauses(url):
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO projects (study_id, code, name, current_phase, responsible_id, "
            "next_milestone) VALUES (%s, 'PRY-2026-001', 'Other (sample)', 3, 'Owner (sample)', "
            "'Review (sample)')",
            (STUDY_B,),
        )

    entries = portfolio(url, STUDY_B)

    assert list(entries) == ["PRY-2026-001"]
    assert entries["PRY-2026-001"]["status"] == "unknown"
    assert entries["PRY-2026-001"]["phase_weeks"] is None

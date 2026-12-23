"""GET /api/projects/{code}/timing on real Postgres (RGB-23 B): RLS, errors and the invariant
that the current phase shows the same weeks as the portfolio on the same day."""

from datetime import datetime, time, timedelta

import psycopg
import pytest
from fastapi.testclient import TestClient

from backend.app.api.dependencies import get_settings
from backend.app.api.main import create_app
from backend.app.shared.clock import STUDIO_TIMEZONE
from backend.app.shared.config import Settings
from backend.app.shared.demo_data import DEMO_STUDY_ID
from backend.app.shared.seed_demo import seed_demo

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
WEEKS = [2, 3, 5, 6, 8, 36, 4]


def days_ago(days):
    """Noon in Madrid `days` calendar days ago.

    Subtracting 24-hour days from the current UTC instant lands on another Madrid date close to
    midnight when the range crosses a daylight saving change.
    """
    return datetime.combine(day(-days), time(12), STUDIO_TIMEZONE)


def day(days_from_today):
    return datetime.now(STUDIO_TIMEZONE).date() + timedelta(days=days_from_today)


def add_project(admin, code, phase, entered_days_ago, *, study=STUDY_A, plan=True, paused=False):
    """A project that entered phases 1..`phase`, the last `entered_days_ago[-1]` days ago."""
    admin.execute(
        "INSERT INTO projects (study_id, code, name, current_phase, responsible_id, "
        "next_milestone, paused) VALUES (%s, %s, %s, %s, 'Owner (sample)', 'Review (sample)', %s)",
        (study, code, f"{code} (sample)", phase, paused),
    )
    if plan:
        admin.execute(
            "INSERT INTO project_plans (study_id, project_id, project_type, scale, weeks, "
            "confirmed_by) SELECT study_id, id, 'industrial', 'medium', %s, 'user-1' "
            "FROM projects WHERE code = %s AND study_id = %s",
            (WEEKS, code, study),
        )
    for to_phase, ago in enumerate(entered_days_ago, start=1):
        admin.execute(
            "INSERT INTO promotions (study_id, project_id, action, from_phase, to_phase, "
            "user_id, outcome, created_at) SELECT study_id, id, 'promote', %s, %s, 'user-1', "
            "'ok', %s FROM projects WHERE code = %s AND study_id = %s",
            (to_phase - 1, to_phase, days_ago(ago), code, study),
        )


def add_pause(admin, code, phase, started, resumed=None, *, study=STUDY_A, reason="other"):
    """A pause from `started` days ago until `resumed` days ago (open when None)."""
    admin.execute(
        "INSERT INTO pauses (study_id, project_id, phase, reason, started_on, "
        "expected_resumption, resumed_on, opened_by, closed_by) SELECT study_id, id, %s, %s, "
        "%s, %s, %s, 'user-1', %s FROM projects WHERE code = %s AND study_id = %s",
        (
            phase,
            reason,
            day(-started),
            day(10),
            None if resumed is None else day(-resumed),
            None if resumed is None else "user-1",
            code,
            study,
        ),
    )


@pytest.fixture
def url(schema_url):
    url, _ = schema_url
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO studies (id, name) VALUES (%s, 'A (sample)'), (%s, 'B (sample)')",
            (STUDY_A, STUDY_B),
        )
        # Normal: phase 3, entered 10 days ago.
        add_project(admin, "PRY-2026-001", 3, [50, 35, 10])
        # Paused now, in phase 2, with an earlier closed pause in phase 1.
        add_project(admin, "PRY-2026-002", 2, [40, 20], paused=True)
        add_pause(admin, "PRY-2026-002", 1, 30, 25, reason="internal_decision")
        add_pause(admin, "PRY-2026-002", 2, 6, reason="client_wait")
        # Closed pauses in the current phase.
        add_project(admin, "PRY-2026-003", 4, [90, 80, 60, 30])
        add_pause(admin, "PRY-2026-003", 4, 25, 18)
        add_pause(admin, "PRY-2026-003", 4, 10, 8, reason="authority_wait")
        # Started without a plan.
        add_project(admin, "PRY-2026-004", 1, [5], plan=False)
        # Opportunity.
        admin.execute(
            "INSERT INTO projects (study_id, code, name, current_phase) "
            "VALUES (%s, 'PRY-2026-005', 'Opportunity (sample)', 0)",
            (STUDY_A,),
        )
        # Inconsistent data: a phase 2 pause that runs into phase 3.
        add_project(admin, "PRY-2026-006", 3, [40, 30, 10])
        add_pause(admin, "PRY-2026-006", 2, 14, 4)
        # The last phase (Cierre), still running.
        add_project(admin, "PRY-2026-007", 7, [200, 180, 160, 140, 120, 30, 6])
        # Another study with a project of the same code.
        add_project(admin, "PRY-2026-001", 1, [3], study=STUDY_B)
    return url


def client_for(url, study=STUDY_A, role="partner"):
    settings = Settings(_env_file=None, database_url=url, dev_study_id=study, dev_role=role)
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app)


def timing(url, code, study=STUDY_A):
    return client_for(url, study).get(f"/api/projects/{code}/timing")


def assert_matches_the_portfolio(url, study):
    """For every project of the study: the current phase of the timing equals the portfolio."""
    client = client_for(url, study)
    rows = client.get("/api/portfolio").json()["projects"]
    assert rows
    for row in rows:
        response = client.get(f"/api/projects/{row['code']}/timing")
        if row["phase_weeks"] is None:
            assert response.status_code == 404, row["code"]
            assert response.json()["detail"]["code"] == "timing_not_available", row["code"]
            continue
        assert response.status_code == 200, row["code"]
        body = response.json()
        current = body["phases"][body["current_phase"] - 1]
        assert body["current_phase"] == row["phase"], row["code"]
        assert {"active": current["active_weeks"], "planned": current["planned_weeks"]} == row[
            "phase_weeks"
        ], row["code"]


def test_a_normal_project_has_its_phases_totals_and_no_pauses(url):
    response = timing(url, "PRY-2026-001")

    assert response.status_code == 200
    body = response.json()
    assert body["code"] == "PRY-2026-001"
    assert body["current_phase"] == 3
    assert [p["phase"] for p in body["phases"]] == [1, 2, 3, 4, 5, 6, 7]
    assert [p["planned_weeks"] for p in body["phases"]] == WEEKS
    assert [p["active_weeks"] for p in body["phases"][:4]] == [2.1, 3.6, 1.4, 0.0]
    assert body["pauses"] == []
    assert body["active_pause"] is None
    assert body["total_active_weeks"] == 7.1  # 50 days
    assert body["total_planned_weeks"] == sum(WEEKS)
    assert body["total_paused_weeks"] == 0.0
    assert body["calendar_weeks"] == 7.1
    # Phase 1: 15 - 14 = +1; phase 2: 25 - 21 = +4; phase 3 (current) has no excess.
    assert body["deviation_weeks"] == 0.7


def test_a_paused_project_has_its_clock_stopped_and_the_open_pause_first(url):
    body = timing(url, "PRY-2026-002").json()

    assert body["phases"][1] == {
        "phase": 2,
        "planned_weeks": 3,
        "active_weeks": 2.0,  # 14 active days of 20
        "paused_weeks": 0.9,
    }
    assert body["active_pause"] == {
        "from": day(-6).isoformat(),
        "reason": "client_wait",
        "expected_resumption": day(10).isoformat(),
    }
    assert body["pauses"] == [
        {
            "from": day(-6).isoformat(),
            "to": None,
            "phase": 2,
            "reason": "client_wait",
            "weeks": 0.9,
        },
        {
            "from": day(-30).isoformat(),
            "to": day(-25).isoformat(),
            "phase": 1,
            "reason": "internal_decision",
            "weeks": 0.7,
        },
    ]
    assert body["total_paused_weeks"] == 1.6  # 11 days


def test_closed_pauses_of_the_current_phase_are_subtracted(url):
    body = timing(url, "PRY-2026-003").json()

    assert body["phases"][3]["active_weeks"] == 3.0  # 30 - 7 - 2 = 21 days
    assert body["phases"][3]["paused_weeks"] == 1.3
    assert body["active_pause"] is None


def test_the_last_phase_counts_like_any_other(url):
    body = timing(url, "PRY-2026-007").json()

    assert body["current_phase"] == 7
    assert body["phases"][6]["active_weeks"] == 0.9  # 6 days
    assert body["phases"][4]["active_weeks"] == 12.9  # phase 5: 90 days


def test_an_opportunity_has_no_timing(url):
    response = timing(url, "PRY-2026-005")

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "timing_not_available"


def test_a_project_started_without_a_plan_has_no_timing(url):
    response = timing(url, "PRY-2026-004")

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "timing_not_available"


def test_an_unknown_code_is_not_found(url):
    response = timing(url, "PRY-2099-999")

    assert response.status_code == 404
    assert response.json() == {
        "detail": {"code": "project_not_found", "message": "No existe el proyecto PRY-2099-999."}
    }


def test_a_project_of_another_study_is_not_found(url):
    response = timing(url, "PRY-2026-003", study=STUDY_B)

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "project_not_found"


def test_each_study_sees_only_its_own_project_with_a_shared_code(url):
    mine = timing(url, "PRY-2026-001").json()
    theirs = timing(url, "PRY-2026-001", study=STUDY_B).json()

    assert (mine["current_phase"], theirs["current_phase"]) == (3, 1)
    assert theirs["phases"][0]["active_weeks"] == 0.4  # 3 days


def test_any_member_can_read_it(url):
    response = client_for(url, role="site_collaborator").get("/api/projects/PRY-2026-001/timing")

    assert response.status_code == 200


def test_reading_writes_nothing_to_the_audit_log(url):
    with psycopg.connect(url) as admin:
        before = admin.execute("SELECT count(*) FROM audit_events").fetchone()

    timing(url, "PRY-2026-001")
    timing(url, "PRY-2099-999")

    with psycopg.connect(url) as admin:
        assert admin.execute("SELECT count(*) FROM audit_events").fetchone() == before


def test_the_current_phase_matches_the_portfolio_in_every_case(url):
    assert_matches_the_portfolio(url, STUDY_A)
    assert_matches_the_portfolio(url, STUDY_B)


def test_the_current_phase_matches_the_portfolio_for_every_demo_project(url):
    seed_demo(url)

    assert_matches_the_portfolio(url, DEMO_STUDY_ID)


def test_a_pause_that_runs_into_the_next_phase_only_counts_in_its_own(url):
    body = timing(url, "PRY-2026-006").json()

    # Phase 2 spans 30 to 10 days ago: the pause (14 to 4 days ago) counts 4 days there.
    assert body["phases"][1]["paused_weeks"] == 0.6
    assert body["phases"][2] == {
        "phase": 3,
        "planned_weeks": 5,
        "active_weeks": 1.4,
        "paused_weeks": 0.0,
    }
    assert body["pauses"][0]["weeks"] == 0.6


def test_pausing_and_resuming_through_the_api_shows_in_the_timing(url):
    client = client_for(url, role="project_director")
    body = {"reason": "authority_wait", "expected_resumption": day(7).isoformat()}

    assert client.post("/api/projects/PRY-2026-001/pause", json=body).status_code == 201
    paused = client.get("/api/projects/PRY-2026-001/timing").json()

    assert paused["active_pause"] == {
        "from": day(0).isoformat(),
        "reason": "authority_wait",
        "expected_resumption": day(7).isoformat(),
    }
    assert paused["pauses"] == [
        {
            "from": day(0).isoformat(),
            "to": None,
            "phase": 3,
            "reason": "authority_wait",
            "weeks": 0.0,
        }
    ]
    assert paused["phases"][2]["active_weeks"] == 1.4
    assert_matches_the_portfolio(url, STUDY_A)

    assert client.post("/api/projects/PRY-2026-001/resume").status_code == 200
    resumed = client.get("/api/projects/PRY-2026-001/timing").json()

    assert resumed["active_pause"] is None
    assert resumed["pauses"][0]["to"] == day(0).isoformat()
    assert resumed["phases"][2]["active_weeks"] == 1.4


@pytest.mark.parametrize("code", ["' OR '1'='1", "pry-2026-001", "PRY-2026-001 ", "%00"])
def test_odd_codes_are_simply_not_found(url, code):
    response = client_for(url).get(f"/api/projects/{code}/timing")

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "project_not_found"

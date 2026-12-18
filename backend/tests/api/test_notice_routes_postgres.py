"""GET /api/notices on real Postgres (AUTH_MODE=dev): the contract end to end, the day cut, the
authority filter, RLS and nothing written."""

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
URL = "/api/notices"
TODAY = datetime.now(timezone.utc).date()


def days_ago(days):
    return (TODAY - timedelta(days=days)).isoformat()


def add_paused_project(admin, study, code, expected, resumed_on=None, phase=3):
    admin.execute(
        "INSERT INTO projects (study_id, code, name, current_phase, paused) "
        "VALUES (%s, %s, %s, %s, %s)",
        (study, code, f"{code} (sample)", phase, resumed_on is None),
    )
    admin.execute(
        "INSERT INTO pauses (study_id, project_id, phase, reason, started_on, "
        "expected_resumption, resumed_on, opened_by, closed_by) "
        "SELECT study_id, id, %s, 'client_wait', %s, %s, %s, 'user-1', %s FROM projects "
        "WHERE code = %s AND study_id = %s",
        (
            phase,
            days_ago(30),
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
        add_paused_project(admin, STUDY_A, "P-B-YESTERDAY", days_ago(1))
        add_paused_project(admin, STUDY_A, "P-A-YESTERDAY", days_ago(1), phase=4)
        add_paused_project(admin, STUDY_A, "P-LATE", days_ago(9))
        add_paused_project(admin, STUDY_A, "P-TODAY", days_ago(0))
        add_paused_project(admin, STUDY_A, "P-RESUMED", days_ago(10), resumed_on=days_ago(2))
        admin.execute(
            "INSERT INTO projects (study_id, code, name, current_phase) VALUES "
            "(%s, 'P-RUNNING', 'Running (sample)', 3)",
            (STUDY_A,),
        )
        add_paused_project(admin, STUDY_B, "P-OTHER-STUDIO", days_ago(3))
    return url


def client_for(url, study_id=STUDY_A, role="partner"):
    settings = Settings(_env_file=None, database_url=url, dev_study_id=study_id, dev_role=role)
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    return TestClient(app)


def test_management_gets_the_overdue_pauses_in_the_contract_shape_and_order(url):
    response = client_for(url).get(URL)

    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 3
    assert [(n["project_code"], n["days_overdue"]) for n in body["notices"]] == [
        ("P-LATE", 9),
        ("P-A-YESTERDAY", 1),
        ("P-B-YESTERDAY", 1),
    ]
    assert body["notices"][0] == {
        "kind": "pause_overdue",
        "project_code": "P-LATE",
        "project_name": "P-LATE (sample)",
        "phase": 3,
        "reason": "client_wait",
        "expected_resumption": days_ago(9),
        "days_overdue": 9,
    }
    assert body["notices"][1]["phase"] == 4


@pytest.mark.parametrize("role", ["architect", "technical_lead", "site_collaborator"])
def test_who_cannot_resume_gets_an_empty_list(url, role):
    assert client_for(url, role=role).get(URL).json() == {"notices": [], "count": 0}


def test_another_studio_sees_only_its_own(url):
    body = client_for(url, STUDY_B).get(URL).json()

    assert [n["project_code"] for n in body["notices"]] == ["P-OTHER-STUDIO"]
    assert body["count"] == 1


def test_reading_writes_nothing(url):
    def snapshot():
        with psycopg.connect(url) as admin:
            return [
                admin.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()
                for table in ("pauses", "projects", "audit_events")
            ]

    before = snapshot()

    client_for(url).get(URL)

    assert snapshot() == before

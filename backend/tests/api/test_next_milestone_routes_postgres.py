"""RGB-11 (B): the next milestone routes against real Postgres, through RLS and the portfolio."""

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
CODE = "PRY-2026-001"
URL = f"/api/projects/{CODE}/next-milestone"


def in_days(days):
    return (datetime.now(timezone.utc).date() + timedelta(days=days)).isoformat()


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
            "INSERT INTO projects (study_id, code, name, current_phase) "
            "VALUES (%s, %s, 'House (sample)', 2)",
            (STUDY_A, CODE),
        )
    return url


@pytest.fixture
def client_for(url):
    def make(study_id=STUDY_A, role="director"):
        settings = Settings(_env_file=None, database_url=url, dev_study_id=study_id, dev_role=role)
        app = create_app(settings)
        app.dependency_overrides[get_settings] = lambda: settings
        return TestClient(app)

    return make


def test_a_saved_milestone_reads_back_and_shows_its_date_in_the_portfolio(client_for):
    client = client_for()
    due = in_days(5)

    saved = client.put(URL, json={"name": "Basic design (sample)", "due_on": due})

    assert saved.status_code == 200
    assert client.get(URL).json() == {
        "name": "Basic design (sample)",
        "due_on": due,
        "can_edit": True,
    }
    (entry,) = client.get("/api/portfolio").json()["projects"]
    assert entry["next_milestone"] == {"name": "Basic design (sample)", "date": due}


def test_an_architect_reads_it_without_permission_and_cannot_change_it(client_for, url):
    client = client_for(role="architect")

    assert client.get(URL).json()["can_edit"] is False
    refused = client.put(URL, json={"name": "Review", "due_on": in_days(1)})

    assert refused.status_code == 403
    assert refused.json()["detail"]["code"] == "no_authority"
    with psycopg.connect(url) as admin:
        outcome = admin.execute("SELECT outcome FROM audit_events").fetchall()
    assert outcome == [("rejected",)]


def test_the_project_director_in_dev_mode_may_change_it(client_for):
    response = client_for(role="project_director").put(
        URL, json={"name": "Review", "due_on": in_days(1)}
    )

    assert response.status_code == 200


def test_another_study_gets_404(client_for):
    client = client_for(study_id=STUDY_B)

    assert client.get(URL).status_code == 404
    assert client.put(URL, json={"name": "Review", "due_on": in_days(1)}).status_code == 404


def test_an_invalid_date_is_422_in_spanish(client_for):
    response = client_for().put(URL, json={"name": "Review", "due_on": "2026-02-30"})

    assert response.status_code == 422
    assert response.json()["detail"] == {
        "code": "invalid_field",
        "message": "El campo «Fecha» no es válido: no es una fecha existente.",
        "field": "due_on",
    }

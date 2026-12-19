"""RGB-16 start and plan against real Postgres: end-to-end start that freezes scoring and plan,
RLS between studies and the database-level immutability of the confirmed plan.

The HTTP contract, validations, permissions and rejections over the in-memory repositories
live in `test_start_routes_fakes.py`."""

import psycopg
import pytest
from fastapi.testclient import TestClient

from backend.app.api.dependencies import get_settings
from backend.app.api.main import create_app
from backend.app.shared.config import Settings

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
CODE = "PRY-2026-001"
WEEKS = [2, 2, 4, 5, 8, 40, 4]
KEYS = ["client_fit", "location", "typology", "budget", "timeline", "source", "probability"]
BODY = {"scale": "medium", "weeks": WEEKS}


@pytest.fixture
def url(schema_url):
    url, _ = schema_url
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO studies (id, name) VALUES (%s, 'A (sample)'), (%s, 'B (sample)')",
            (STUDY_A, STUDY_B),
        )
        admin.execute(
            "INSERT INTO projects (study_id, code, name, current_phase) VALUES "
            "(%s, %s, 'Warehouse (sample)', 0)",
            (STUDY_A, CODE),
        )
        admin.execute(
            "INSERT INTO opportunities (study_id, project_id, client, location, project_type) "
            "SELECT study_id, id, 'Client (sample)', 'Town (sample)', 'industrial' FROM projects"
        )
    return url


@pytest.fixture
def client_for(url):
    def make(study_id=STUDY_A, role="partner"):
        settings = Settings(_env_file=None, database_url=url, dev_study_id=study_id, dev_role=role)
        app = create_app(settings)
        app.dependency_overrides[get_settings] = lambda: settings
        return TestClient(app)

    return make


def rows(url, sql, params=()):
    with psycopg.connect(url, autocommit=True) as admin:
        return admin.execute(sql, params).fetchall()


def score(client, value=3):
    response = client.post(
        f"/api/projects/{CODE}/scoring", json={"ratings": {k: value for k in KEYS}}
    )
    assert response.status_code == 201
    return response.json()


def test_start_promotes_to_phase_1_and_freezes_scoring_and_plan(client_for, url):
    client = client_for()
    score(client)

    response = client.post(f"/api/projects/{CODE}/start", json=BODY)

    assert response.status_code == 200
    body = response.json()
    assert (body["current_phase"], body["frozen_version"]) == (1, 1)
    assert body["plan"]["total"] == 65
    assert rows(url, "SELECT current_phase FROM projects") == [(1,)]
    (content,) = rows(url, "SELECT content FROM frozen_versions WHERE phase = 0")[0]
    assert content["plan"]["weeks"] == WEEKS
    assert content["scoring"]["score"] == 60.0
    assert content["scoring"]["version"] == 1
    plan = client.get(f"/api/projects/{CODE}/plan").json()
    assert (plan["project_type"], plan["scale"], plan["total"]) == ("industrial", "medium", 65)
    assert plan["confirmed_by"] == "sample-user"


def test_get_plan_of_another_study_is_404(client_for):
    client = client_for()
    score(client)
    client.post(f"/api/projects/{CODE}/start", json=BODY)

    other_study = client_for(STUDY_B).get(f"/api/projects/{CODE}/plan")

    assert other_study.status_code == 404
    assert other_study.json()["detail"]["code"] == "project_not_found"


def test_another_study_cannot_start_the_project(client_for, url):
    score(client_for())

    response = client_for(STUDY_B).post(f"/api/projects/{CODE}/start", json=BODY)

    assert response.status_code == 404
    assert rows(url, "SELECT current_phase FROM projects") == [(0,)]
    assert rows(url, "SELECT count(*) FROM project_plans") == [(0,)]
    assert rows(url, "SELECT count(*) FROM frozen_versions") == [(0,)]
    assert rows(url, "SELECT count(*) FROM promotions") == [(0,)]


def test_the_confirmed_plan_cannot_be_altered_through_sql_by_the_app_role(client_for, url):
    client = client_for()
    score(client)
    client.post(f"/api/projects/{CODE}/start", json=BODY)

    with pytest.raises(psycopg.Error):
        with psycopg.connect(url, autocommit=True) as admin:
            admin.execute("SET ROLE rgb_app")
            admin.execute("UPDATE project_plans SET scale = 'large'")

    assert rows(url, "SELECT scale FROM project_plans") == [("medium",)]

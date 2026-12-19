"""Scoring routes against real Postgres: persistence of settings and scorings, audit and RLS
between studies. The HTTP contract, validations, error order and history over the in-memory
repositories live in `test_scoring_routes_fakes.py`."""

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
KEYS = ["client_fit", "location", "typology", "budget", "timeline", "source", "probability"]


def ratings(value=3, **overrides):
    return {**{k: value for k in KEYS}, **overrides}


def weights(value=1, **overrides):
    return {**{k: value for k in KEYS}, **overrides}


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
            "(%s, %s, 'Opportunity (sample)', 0)",
            (STUDY_A, CODE),
        )
    return url


@pytest.fixture
def client_for(url):
    def make(study_id=STUDY_A):
        settings = Settings(_env_file=None, database_url=url, dev_study_id=study_id)
        app = create_app(settings)
        app.dependency_overrides[get_settings] = lambda: settings
        return TestClient(app)

    return make


def audit_rows(url):
    with psycopg.connect(url, autocommit=True) as admin:
        return admin.execute(
            "SELECT entity, entity_id, action, outcome, version FROM audit_events "
            "ORDER BY created_at, id"
        ).fetchall()


def test_defaults_then_save_then_read_settings(client_for):
    client = client_for()
    assert client.get("/api/settings/scoring").json() == {"weights": weights(1), "threshold": 60}

    body = {"weights": weights(2, budget=0.25), "threshold": 75}
    assert client.put("/api/settings/scoring", json=body).status_code == 204

    assert client.get("/api/settings/scoring").json() == body
    assert client_for(STUDY_B).get("/api/settings/scoring").json()["threshold"] == 60


def test_all_threes_scores_60_and_is_audited(client_for, url):
    client = client_for()

    response = client.post(f"/api/projects/{CODE}/scoring", json={"ratings": ratings(3)})

    assert response.status_code == 201
    body = response.json()
    assert body["project_code"] == CODE
    assert (body["version"], body["score"], body["recommendation"]) == (1, 60.0, "pursue")
    assert body["ratings"] == ratings(3)
    assert body["weights"] == weights(1)
    assert body["threshold"] == 60
    assert body["scored_by"]
    assert body["scored_at"].endswith("Z")
    assert audit_rows(url) == [("opportunity_scoring", CODE, "score", "ok", 1)]


def test_another_study_gets_404(client_for):
    response = client_for(STUDY_B).post(
        f"/api/projects/{CODE}/scoring", json={"ratings": ratings(3)}
    )

    assert response.status_code == 404

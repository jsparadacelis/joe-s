"""RGB-38 against real Postgres: the whole change flow over HTTP with its audit, and RLS
between studies. The list, permissions by role and validation errors over the in-memory
repositories live in `test_change_request_routes_fakes.py`.

The composition root wires `PostgresChangeRequests`, `PostgresDeliverableDirectory`, the
project roles and `PostgresAuditLog` in one RLS-scoped transaction per request.
"""

import json

import psycopg
import pytest
from fastapi.testclient import TestClient

from backend.app.api.dependencies import get_settings
from backend.app.api.main import create_app
from backend.app.shared.config import Settings
from backend.tests.changes.application.support import DATA, LINK

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
CODE = "PRY-2026-001"
OTHER_CODE = "PRY-2026-002"
URL = f"/api/projects/{CODE}/change-requests"
USER = "demo-user"
FORM = {**DATA, "affected_documents": [LINK]}


def seed(url):
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO studies (id, name) VALUES (%s, 'A (sample)'), (%s, 'B (sample)')",
            (STUDY_A, STUDY_B),
        )
        admin.execute(
            "INSERT INTO projects (study_id, code, name, current_phase) VALUES "
            "(%s, %s, 'House (sample)', 4), (%s, %s, 'Other house (sample)', 4)",
            (STUDY_A, CODE, STUDY_A, OTHER_CODE),
        )


@pytest.fixture
def url(schema_url):
    url, _ = schema_url
    seed(url)
    return url


@pytest.fixture
def client_for():
    def make(url, study_id=STUDY_A, role="project_director", qualifications=()):
        settings = Settings(
            _env_file=None,
            database_url=url,
            dev_study_id=study_id,
            dev_role=role,
            dev_user_id=USER,
            dev_qualifications=list(qualifications),
        )
        app = create_app(settings)
        app.dependency_overrides[get_settings] = lambda: settings
        return TestClient(app)

    return make


def rows(url, sql, params=()):
    with psycopg.connect(url, autocommit=True) as admin:
        return admin.execute(sql, params).fetchall()


def audit_trail(url):
    return rows(
        url,
        "SELECT entity, action, outcome, version FROM audit_events "
        "WHERE entity = 'change_request' ORDER BY created_at, id",
    )


def create(client, data=FORM):
    return client.post(URL, json=data)


def transition(client, change_id, action, **decision):
    return client.post(f"{URL}/{change_id}/transitions", json={"action": action, **decision})


def decide(client, change_id, action, date="2026-12-15", medium="email"):
    return transition(client, change_id, action, decision_date=date, decision_medium=medium)


class TestFlow:
    def test_proposed_analyzed_approved_implemented(self, url, client_for):
        director = client_for(url, role="project_director")
        architect = client_for(url, role="architect")

        created = create(architect)
        assert created.status_code == 201
        change = created.json()
        change_id = change["id"]
        assert (change["status"], change["version"]) == ("proposed", 1)
        assert change["impact"] == FORM["impact"]
        assert change["permissions"] == {"can_edit": True, "actions": ["analyze"]}

        edited = architect.patch(f"{URL}/{change_id}", json={"decision": "Pendiente (sample)"})
        assert edited.status_code == 200
        assert edited.json()["decision"] == "Pendiente (sample)"

        analyzed = transition(architect, change_id, "analyze")
        assert analyzed.status_code == 200
        assert (analyzed.json()["status"], analyzed.json()["version"]) == ("analyzed", 2)
        assert analyzed.json()["permissions"]["actions"] == []

        approved = decide(director, change_id, "approve", medium="signature")
        assert approved.status_code == 200
        body = approved.json()
        assert (body["status"], body["version"]) == ("approved", 3)
        assert (body["decision_date"], body["decision_medium"], body["decided_by"]) == (
            "2026-12-15",
            "signature",
            USER,
        )
        assert body["permissions"] == {"can_edit": False, "actions": ["implement"]}

        locked = director.patch(f"{URL}/{change_id}", json={"decision": "Otra (sample)"})
        assert locked.status_code == 409
        assert locked.json()["detail"]["code"] == "change_request_locked"

        implemented = transition(architect, change_id, "implement")
        assert implemented.status_code == 200
        assert (implemented.json()["status"], implemented.json()["version"]) == (
            "implemented",
            4,
        )
        assert implemented.json()["decided_by"] == USER

        assert audit_trail(url) == [
            ("change_request", "create", "ok", 1),
            ("change_request", "update", "ok", 1),
            ("change_request", "analyze", "ok", 2),
            ("change_request", "approve", "ok", 3),
            ("change_request", "update", "rejected", 3),
            ("change_request", "implement", "ok", 4),
        ]


class TestStudies:
    def test_another_study_gets_404_and_changes_nothing(self, url, client_for):
        change_id = create(client_for(url)).json()["id"]
        outsider = client_for(url, study_id=STUDY_B)

        assert outsider.get(URL).status_code == 404
        assert create(outsider).status_code == 404
        assert outsider.patch(f"{URL}/{change_id}", json={"cause": "x"}).status_code == 404
        assert rows(url, "SELECT count(*), max(cause) FROM change_requests") == [(1, FORM["cause"])]


@pytest.mark.parametrize("action", ["", " ", "a\x00b", "\ud800", None, 123, "x" * 100_000])
def test_malformed_transition_actions_are_rejected_safely_and_audited(url, client_for, action):
    editor = client_for(url, role="project_director")
    change_id = create(editor).json()["id"]

    response = editor.post(
        f"{URL}/{change_id}/transitions",
        content=json.dumps({"action": action}),
        headers={"content-type": "application/json"},
    )

    assert 400 <= response.status_code < 500
    assert len(response.content) < 2000
    assert response.json()["detail"]["code"] == "invalid_transition"
    assert response.json()["detail"]["transition"] == "unknown"
    assert audit_trail(url) == [
        ("change_request", "create", "ok", 1),
        ("change_request", "unknown", "rejected", 1),
    ]

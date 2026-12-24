"""RGB-39 against real Postgres: a risk that becomes a linked issue and a chain of decisions
over HTTP with their audit trail, the owner from another study and RLS between studies.

Issues, proposals from alerts, permissions by role and validation errors over the in-memory
repositories live in `test_risk_routes_fakes.py`.
"""

import json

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
RISKS = f"/api/projects/{CODE}/risks"
DECISIONS = f"/api/projects/{CODE}/decisions"
USER = "demo-user"
DESCRIPTION = "Retraso en la licencia municipal (sample)"
SUMMARY = "El cliente elige fachada ventilada (sample)"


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
            "(%s, %s, 'House (sample)', 4)",
            (STUDY_A, CODE),
        )
    return url


def rows(url, sql, params=()):
    with psycopg.connect(url, autocommit=True) as admin:
        return admin.execute(sql, params).fetchall()


@pytest.fixture
def owner(url):
    ((member_id,),) = rows(
        url,
        "INSERT INTO study_members (study_id, email, role, status, invited_by) "
        "VALUES (%s, 'owner@example.test', 'architect', 'active', 'seed') RETURNING id::text",
        (STUDY_A,),
    )
    return member_id


@pytest.fixture
def foreign_owner(url):
    ((member_id,),) = rows(
        url,
        "INSERT INTO study_members (study_id, email, role, status, invited_by) "
        "VALUES (%s, 'foreign@example.test', 'architect', 'active', 'seed') RETURNING id::text",
        (STUDY_B,),
    )
    return member_id


@pytest.fixture
def client_for():
    def make(url, study_id=STUDY_A, role="project_director"):
        settings = Settings(
            _env_file=None,
            database_url=url,
            dev_study_id=study_id,
            dev_role=role,
            dev_user_id=USER,
        )
        app = create_app(settings)
        app.dependency_overrides[get_settings] = lambda: settings
        return TestClient(app)

    return make


def audit_trail(url, entity):
    return [
        (row[0], row[1])
        for row in rows(
            url,
            "SELECT action, outcome FROM audit_events WHERE entity = %s ORDER BY created_at, id",
            (entity,),
        )
    ]


def a_risk(owner_id, **changes):
    return {
        "kind": "risk",
        "description": DESCRIPTION,
        "impact": "high",
        "owner_id": owner_id,
        "response": "Pedir cita previa (sample)",
        "review_on": "2027-01-15",
        **changes,
    }


def transition(client, risk_id, action, reason=None):
    body = {"action": action} if reason is None else {"action": action, "reason": reason}
    return client.post(f"{RISKS}/{risk_id}/transitions", json=body)


class TestRisks:
    def test_a_risk_occurs_and_becomes_a_linked_issue(self, url, client_for, owner):
        editor = client_for(url)

        created = editor.post(RISKS, json=a_risk(owner))
        assert created.status_code == 201
        risk = created.json()
        assert (risk["kind"], risk["status"], risk["version"], risk["owner_id"]) == (
            "risk",
            "open",
            1,
            owner,
        )
        assert risk["permissions"] == {"can_edit": True, "actions": ["close", "occur"]}

        edited = editor.patch(f"{RISKS}/{risk['id']}", json={"impact": "medium"})
        assert edited.status_code == 200
        assert (edited.json()["impact"], edited.json()["version"]) == ("medium", 2)

        occurred = transition(editor, risk["id"], "occur")
        assert occurred.status_code == 200
        assert occurred.json()["status"] == "closed"
        issue_id = occurred.json()["issue_id"]
        assert issue_id

        listed = editor.get(RISKS).json()
        assert [(r["id"], r["kind"], r["status"]) for r in listed] == [
            (risk["id"], "risk", "closed"),
            (issue_id, "issue", "open"),
        ]
        assert listed[1]["from_risk_id"] == risk["id"]
        assert (listed[1]["impact"], listed[1]["owner_id"]) == ("medium", owner)

        locked = editor.patch(f"{RISKS}/{risk['id']}", json={"impact": "low"})
        assert locked.status_code == 409
        assert locked.json()["detail"]["code"] == "risk_locked"

        assert transition(editor, issue_id, "close").json()["status"] == "closed"
        assert audit_trail(url, "risk") == [
            ("create", "ok"),
            ("update", "ok"),
            ("occur", "ok"),
            ("create", "ok"),
            ("update", "rejected"),
            ("close", "ok"),
        ]
        assert rows(url, "SELECT DISTINCT user_id FROM audit_events") == [(USER,)]
        assert rows(url, "SELECT version FROM audit_events WHERE action = 'occur'") == [(3,)]

    def test_the_owner_must_belong_to_the_study(self, url, client_for, foreign_owner):
        response = client_for(url).post(RISKS, json=a_risk(foreign_owner))

        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "invalid_field"
        assert response.json()["detail"]["field"] == "owner_id"
        assert rows(url, "SELECT count(*) FROM risks") == [(0,)]
        assert audit_trail(url, "risk") == [("create", "rejected")]


class TestDecisions:
    def test_a_decision_is_replaced_by_recording_another(self, url, client_for):
        editor = client_for(url)
        data = {"summary": SUMMARY, "decided_by": "Cliente (sample)", "decided_on": "2026-12-01"}

        first = editor.post(DECISIONS, json=data)
        assert first.status_code == 201
        first_id = first.json()["id"]
        assert (first.json()["recorded_by"], first.json()["supersedes"]) == (USER, None)

        second = editor.post(
            DECISIONS,
            json={**data, "summary": "Fachada de ladrillo (sample)", "supersedes": first_id},
        )
        assert second.status_code == 201
        assert second.json()["supersedes"] == first_id

        twice = editor.post(DECISIONS, json={**data, "supersedes": first_id})
        assert twice.status_code == 409
        assert twice.json()["detail"]["code"] == "decision_already_superseded"

        listed = editor.get(DECISIONS).json()
        assert [(d["id"], d["superseded_by"], d["permissions"]) for d in listed] == [
            (first_id, second.json()["id"], {"can_supersede": False}),
            (second.json()["id"], None, {"can_supersede": True}),
        ]
        assert rows(url, "SELECT summary FROM decisions ORDER BY created_at") == [
            (SUMMARY,),
            ("Fachada de ladrillo (sample)",),
        ]
        assert audit_trail(url, "decision") == [
            ("create", "ok"),
            ("supersede", "ok"),
            ("supersede", "rejected"),
        ]


class TestIsolation:
    def test_another_study_gets_404_and_changes_nothing(self, url, client_for, owner):
        client_for(url).post(RISKS, json=a_risk(owner))
        outsider = client_for(url, study_id=STUDY_B)

        assert outsider.get(RISKS).status_code == 404
        assert outsider.post(RISKS, json=a_risk(owner)).status_code == 404
        assert outsider.get(DECISIONS).status_code == 404
        assert (
            outsider.post(
                DECISIONS,
                json={"summary": SUMMARY, "decided_by": "Cliente", "decided_on": "2026-12-01"},
            ).status_code
            == 404
        )
        assert rows(url, "SELECT count(*) FROM risks") == [(1,)]
        assert rows(url, "SELECT count(*) FROM decisions") == [(0,)]


@pytest.mark.parametrize("action", ["", " ", "a\x00b", "\ud800", None, 123, "x" * 100_000])
def test_malformed_transition_actions_are_rejected_safely_and_audited(
    url, client_for, owner, action
):
    editor = client_for(url)
    risk_id = editor.post(RISKS, json=a_risk(owner)).json()["id"]

    response = editor.post(
        f"{RISKS}/{risk_id}/transitions",
        content=json.dumps({"action": action}),
        headers={"content-type": "application/json"},
    )

    assert 400 <= response.status_code < 500
    assert len(response.content) < 2000
    assert response.json()["detail"]["code"] == "invalid_transition"
    assert response.json()["detail"]["transition"] == "unknown"
    assert audit_trail(url, "risk") == [("create", "ok"), ("unknown", "rejected")]

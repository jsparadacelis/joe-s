"""RGB-36 against real Postgres: the whole documentary flow over HTTP with its immutable
issued versions and audit, and RLS between studies.

Listing, permissions by role and validation errors over the in-memory repositories live in
`test_deliverable_routes_fakes.py`.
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
URL = f"/api/projects/{CODE}/deliverables"
USER = "demo-user"
NAME = "Memoria de proyecto básico (sample)"
OTHER_NAME = "Planos de proyecto básico (sample)"
LINK = "https://example.test/documents/basico"


def seed(url, phase=4):
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO studies (id, name) VALUES (%s, 'A (sample)'), (%s, 'B (sample)')",
            (STUDY_A, STUDY_B),
        )
        admin.execute(
            "INSERT INTO projects (study_id, code, name, current_phase) VALUES "
            "(%s, %s, 'House (sample)', %s)",
            (STUDY_A, CODE, phase),
        )


@pytest.fixture
def base_url(schema_url):
    url, _ = schema_url
    return url


@pytest.fixture
def url(base_url):
    seed(base_url)
    return base_url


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


def audit_actions(url):
    return [
        (row[0], row[1], row[2])
        for row in rows(
            url, "SELECT entity, action, outcome FROM audit_events ORDER BY created_at, id"
        )
    ]


def create(client, name=NAME, link=LINK):
    return client.post(URL, json={"name": name, "folder_link": link})


def transition(client, deliverable_id, action):
    return client.post(f"{URL}/{deliverable_id}/transitions", json={"action": action})


class TestFlow:
    def test_the_whole_documentary_lifecycle(self, url, client_for):
        editor = client_for(url, role="project_director")
        technical_lead = client_for(url, role="technical_lead")
        signatory = client_for(url, role="architect", qualifications=("licensed_signatory",))

        created = create(editor)
        assert created.status_code == 201
        deliverable = created.json()
        deliverable_id = deliverable["id"]
        assert (deliverable["status"], deliverable["version"]) == ("draft", 1)
        assert deliverable["permissions"] == {"can_edit": True, "actions": ["submit", "archive"]}

        edited = editor.patch(f"{URL}/{deliverable_id}", json={"name": OTHER_NAME})
        assert edited.status_code == 200
        assert edited.json()["name"] == OTHER_NAME

        assert transition(editor, deliverable_id, "submit").status_code == 200
        approved = transition(technical_lead, deliverable_id, "approve")
        assert approved.status_code == 200
        assert approved.json()["status"] == "approved"
        assert approved.json()["approver"] == USER

        issued = transition(signatory, deliverable_id, "issue")
        assert issued.status_code == 200
        assert issued.json()["status"] == "issued"
        assert issued.json()["signatory"] == USER
        assert issued.json()["issued_at"] is not None
        assert rows(
            url,
            "SELECT version, status, signatory, name FROM deliverable_versions ORDER BY version",
        ) == [(1, "issued", USER, OTHER_NAME)]

        locked = editor.patch(f"{URL}/{deliverable_id}", json={"name": "Late (sample)"})
        assert locked.status_code == 409
        assert locked.json()["detail"]["code"] == "deliverable_locked"

        corrected = transition(editor, deliverable_id, "correct")
        assert corrected.status_code == 200
        assert (corrected.json()["status"], corrected.json()["version"]) == ("corrected", 2)
        assert corrected.json()["issued_at"] is None
        assert rows(url, "SELECT version, name FROM deliverable_versions") == [(1, OTHER_NAME)]

        assert transition(editor, deliverable_id, "submit").status_code == 200
        assert transition(technical_lead, deliverable_id, "approve").status_code == 200
        assert transition(signatory, deliverable_id, "issue").status_code == 200
        assert rows(url, "SELECT version, status FROM deliverable_versions ORDER BY version") == [
            (1, "issued"),
            (2, "issued"),
        ]

        assert transition(editor, deliverable_id, "finalize").status_code == 200
        archived = transition(editor, deliverable_id, "archive")
        assert archived.status_code == 200
        assert archived.json()["status"] == "archived"

        assert audit_actions(url) == [
            ("deliverable", "create", "ok"),
            ("deliverable", "update", "ok"),
            ("deliverable", "submit", "ok"),
            ("deliverable", "approve", "ok"),
            ("deliverable", "issue", "ok"),
            ("deliverable", "update", "rejected"),
            ("deliverable", "correct", "ok"),
            ("deliverable", "submit", "ok"),
            ("deliverable", "approve", "ok"),
            ("deliverable", "issue", "ok"),
            ("deliverable", "finalize", "ok"),
            ("deliverable", "archive", "ok"),
        ]


class TestStudies:
    def test_another_study_gets_404_and_changes_nothing(self, url, client_for):
        assert client_for(url, study_id=STUDY_B).get(URL).status_code == 404
        assert (
            client_for(url, study_id=STUDY_B)
            .post(URL, json={"name": NAME, "folder_link": LINK})
            .status_code
            == 404
        )
        assert rows(url, "SELECT count(*) FROM deliverables") == [(0,)]


@pytest.mark.parametrize("action", ["", " ", "a\x00b", "\ud800", None, 123, "x" * 100_000])
def test_malformed_transition_actions_are_rejected_safely_and_audited(url, client_for, action):
    editor = client_for(url, role="project_director")
    deliverable_id = create(editor).json()["id"]

    response = editor.post(
        f"{URL}/{deliverable_id}/transitions",
        content=json.dumps({"action": action}),
        headers={"content-type": "application/json"},
    )

    assert 400 <= response.status_code < 500
    assert len(response.content) < 2000
    assert response.json()["detail"]["code"] == "invalid_transition"
    assert response.json()["detail"]["transition"] == "unknown"
    assert audit_actions(url) == [
        ("deliverable", "create", "ok"),
        ("deliverable", "unknown", "rejected"),
    ]

"""RGB-37 against real Postgres: a whole municipal procedure over HTTP (presentation, requirement
with its correction deliverable, tasks, correction and license) with the authority wait pauses,
the immutable issued version, the audit trail and RLS between studies.

Permissions by role, validation errors and every rejection over the in-memory repositories live
in `test_municipal_routes_fakes.py`.
"""

from datetime import timedelta

import psycopg
import pytest
from fastapi.testclient import TestClient

from backend.app.api.dependencies import get_settings
from backend.app.api.main import create_app
from backend.app.shared.clock import studio_today
from backend.app.shared.config import Settings

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
CODE = "PRY-2026-001"
MUNICIPAL = f"/api/projects/{CODE}/municipal"
USER = "demo-user"
LINK = "https://drive.example.test/folders/sample"
TODAY = studio_today()
EXPECTED = (TODAY + timedelta(days=30)).isoformat()


def rows(url, sql, params=()):
    with psycopg.connect(url, autocommit=True) as admin:
        cursor = admin.execute(sql, params)
        return cursor.fetchall() if cursor.description else []


@pytest.fixture
def url(schema_url):
    url, _ = schema_url
    rows(
        url,
        "INSERT INTO studies (id, name) VALUES (%s, 'A (sample)'), (%s, 'B (sample)')",
        (STUDY_A, STUDY_B),
    )
    rows(
        url,
        "INSERT INTO projects (study_id, code, name, current_phase) "
        "VALUES (%s, %s, 'House (sample)', 4)",
        (STUDY_A, CODE),
    )
    return url


@pytest.fixture
def issued(url):
    ((deliverable_id,),) = rows(
        url,
        "INSERT INTO deliverables (study_id, project_id, name, phase, status, version, author, "
        "signatory, issued_at, folder_link) SELECT study_id, id, 'Proyecto básico (sample)', 4, "
        "'issued', 1, 'demo-user', 'demo-user', now(), %s FROM projects WHERE code = %s "
        "RETURNING id::text",
        (LINK, CODE),
    )
    rows(
        url,
        "INSERT INTO deliverable_versions (study_id, deliverable_id, project_id, version, name, "
        "phase, status, author, signatory, issued_at, folder_link, frozen_by) SELECT study_id, "
        "id, project_id, version, name, phase, status, author, signatory, issued_at, "
        "folder_link, 'demo-user' FROM deliverables WHERE id = %s::uuid",
        (deliverable_id,),
    )
    return deliverable_id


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


def pauses(url):
    return rows(
        url,
        "SELECT reason, resumed_on IS NULL FROM pauses ORDER BY started_on, created_at, id",
    )


def audit_trail(url):
    return rows(
        url,
        "SELECT entity, action, outcome, version FROM audit_events "
        # Events of one transaction share `now()`: the procedure's event goes before the
        # deliverable's.
        "WHERE entity IN ('municipal_procedure', 'deliverable') "
        "ORDER BY created_at, entity DESC",
    )


def test_a_whole_procedure_over_http(url, client_for, issued):
    editor = client_for(url)

    presented = editor.post(MUNICIPAL, json={"expected_resumption": EXPECTED})
    assert presented.status_code == 201
    assert pauses(url) == [("authority_wait", True)]
    assert editor.get(MUNICIPAL).json()["procedure"]["expected_answer"] == EXPECTED

    required = editor.post(
        f"{MUNICIPAL}/requirements",
        json={
            "description": "Falta la accesibilidad (sample)",
            "received_on": TODAY.isoformat(),
            "due_on": (TODAY + timedelta(days=15)).isoformat(),
            "tasks": ["Memoria (sample)", "Plano 3 (sample)"],
        },
    )
    assert required.status_code == 201
    requirement = required.json()["requirements"][0]
    assert (requirement["issued_version"], requirement["correction_version"]) == (1, 2)
    assert rows(url, "SELECT status, version FROM deliverables") == [("corrected", 2)]
    assert rows(url, "SELECT status, version FROM deliverable_versions") == [("issued", 1)]
    assert pauses(url) == [("authority_wait", False)]
    assert editor.get(MUNICIPAL).json()["procedure"]["expected_answer"] is None

    early = editor.post(
        f"{MUNICIPAL}/requirements/{requirement['id']}/correct",
        json={"expected_resumption": EXPECTED},
    )
    assert early.status_code == 409
    assert early.json()["detail"]["code"] == "pending_tasks"

    for task in requirement["tasks"]:
        marked = editor.patch(
            f"{MUNICIPAL}/requirements/{requirement['id']}/tasks/{task['id']}",
            json={"done": True},
        )
        assert marked.status_code == 200
    corrected = editor.post(
        f"{MUNICIPAL}/requirements/{requirement['id']}/correct",
        json={"expected_resumption": EXPECTED},
    )
    assert corrected.status_code == 200
    assert pauses(url) == [("authority_wait", False), ("authority_wait", True)]

    granted = editor.post(f"{MUNICIPAL}/license", json={"conditions": ["Fianza (sample)"]})
    assert granted.status_code == 200
    body = editor.get(MUNICIPAL).json()
    assert body["can_present"] is False
    assert body["procedure"] == granted.json()
    assert (body["procedure"]["status"], body["procedure"]["version"]) == ("granted", 6)
    assert body["procedure"]["license_conditions"] == ["Fianza (sample)"]
    assert pauses(url) == [("authority_wait", False), ("authority_wait", False)]
    assert rows(url, "SELECT paused FROM projects") == [(False,)]
    assert audit_trail(url) == [
        ("municipal_procedure", "present", "ok", 1),
        ("municipal_procedure", "require", "ok", 2),
        ("deliverable", "correct", "ok", 2),
        ("municipal_procedure", "correct", "rejected", 2),
        ("municipal_procedure", "update_task", "ok", 3),
        ("municipal_procedure", "update_task", "ok", 4),
        ("municipal_procedure", "correct", "ok", 5),
        ("municipal_procedure", "grant", "ok", 6),
    ]


def test_another_study_neither_reads_nor_writes_the_procedure(url, client_for):
    client_for(url).post(MUNICIPAL, json={"expected_resumption": EXPECTED})
    foreign = client_for(url, study_id=STUDY_B)

    responses = [
        foreign.get(MUNICIPAL),
        foreign.post(MUNICIPAL, json={"expected_resumption": EXPECTED}),
        foreign.post(f"{MUNICIPAL}/license", json={"conditions": ["x (sample)"]}),
    ]

    assert [r.status_code for r in responses] == [404, 404, 404]
    assert rows(url, "SELECT status, version FROM municipal_procedures") == [("presented", 1)]


def test_a_rejection_is_audited_and_changes_nothing(url, client_for):
    reader = client_for(url, role="administration")

    response = reader.post(MUNICIPAL, json={"expected_resumption": EXPECTED})

    assert response.status_code == 403
    assert rows(url, "SELECT count(*) FROM municipal_procedures") == [(0,)]
    assert rows(url, "SELECT count(*) FROM pauses") == [(0,)]
    assert rows(
        url,
        "SELECT entity_id, action, outcome FROM audit_events WHERE entity = %s",
        ("municipal_procedure",),
    ) == [(CODE, "present", "rejected")]

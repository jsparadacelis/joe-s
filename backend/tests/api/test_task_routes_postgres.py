"""RGB-40 task board over HTTP against real Postgres: tasks by phase, weekly commitments,
miss causes, the WIP limit, audit trail, RLS between studies and malformed ids/dates.

Permissions by role, validation errors and exact JSON over the in-memory repositories live in
`test_task_routes_fakes.py`.
"""

import json
from datetime import timedelta

import psycopg
import pytest
from fastapi.testclient import TestClient

from backend.app.api.dependencies import get_settings
from backend.app.api.main import create_app
from backend.app.shared.clock import studio_today
from backend.app.shared.config import Settings
from backend.app.tasks.domain.commitment import week_start_of

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
CODE = "PRY-2026-001"
OTHER_CODE = "PRY-2026-002"
TASKS = f"/api/projects/{CODE}/tasks"
WIP_LIMIT = f"/api/projects/{CODE}/wip-limit"
USER = "demo-user"
TITLE = "Revisar la memoria del proyecto (sample)"
REASON = "Ya no hace falta para el cliente (sample)"
CAUSE = "El cliente no envió la documentación (sample)"
TODAY = studio_today()
WEEK = week_start_of(TODAY)
NEXT_WEEK = WEEK + timedelta(days=7)
PREVIOUS_WEEK = WEEK - timedelta(days=7)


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
        "INSERT INTO projects (study_id, code, name, current_phase) VALUES "
        "(%s, %s, 'House (sample)', 4), (%s, %s, 'Other house (sample)', 4)",
        (STUDY_A, CODE, STUDY_A, OTHER_CODE),
    )
    return url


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
def foreign_member(url):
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


def project_id(url, code=CODE):
    ((found,),) = rows(url, "SELECT id::text FROM projects WHERE code = %s", (code,))
    return found


def create(client, **body):
    return client.post(TASKS, json={"title": TITLE, **body})


def transition(client, task_id, action, reason=None):
    body = {"action": action} if reason is None else {"action": action, "reason": reason}
    return client.post(f"{TASKS}/{task_id}/transitions", json=body)


def audit_trail(url, entity):
    return [
        (row[0], row[1], row[2], row[3])
        for row in rows(
            url,
            "SELECT action, outcome, version, entity FROM audit_events "
            "WHERE entity = %s ORDER BY created_at, id",
            (entity,),
        )
    ]


def insert_task(url, *, phase=4, status="todo", completed_on=None, discard_reason=None):
    ((task_id,),) = rows(
        url,
        "INSERT INTO project_tasks (study_id, project_id, phase, title, status, "
        "discard_reason, completed_on, created_by, version) "
        "SELECT study_id, id, %s, %s, %s, %s, %s, %s, 1 FROM projects WHERE code = %s "
        "RETURNING id::text",
        (phase, TITLE, status, discard_reason, completed_on, USER, CODE),
    )
    return task_id


def insert_commitment(url, task_id, week_start, *, version=1, miss_cause=None):
    extra_columns = ""
    extra_select = ""
    extra_params = []
    if miss_cause is not None:
        extra_columns = ", miss_cause, cause_recorded_by, cause_recorded_at"
        extra_select = ", %s, %s, now()"
        extra_params = [miss_cause, USER]
    rows(
        url,
        "INSERT INTO task_commitments (study_id, project_id, task_id, week_start, "
        "committed_by, committed_at, version" + extra_columns + ") "
        "SELECT study_id, %s::uuid, %s::uuid, %s, %s, now(), %s" + extra_select + " "
        "FROM projects WHERE id = %s::uuid",
        (project_id(url), task_id, week_start, USER, version, *extra_params, project_id(url)),
    )


def test_a_task_board_flow_over_http(url, client_for, owner):
    editor = client_for(url)

    board = editor.get(TASKS)
    assert board.status_code == 200
    assert board.json() == {
        "phase": 4,
        "current_phase": 4,
        "week_start": WEEK.isoformat(),
        "wip_limit": 4,
        "over_limit": False,
        "columns": {"todo": [], "in_progress": [], "done_this_week": []},
        "commitment": {"total": 0, "fulfilled": 0},
        "pending_causes": [],
        "permissions": {"can_edit": True, "can_edit_wip_limit": True},
    }

    created = create(editor, assignee_id=owner)
    assert created.status_code == 201
    task = created.json()
    task_id = task["id"]
    assert (
        task["phase"],
        task["title"],
        task["assignee_id"],
        task["status"],
        task["version"],
        task["created_by"],
    ) == (4, TITLE, owner, "todo", 1, USER)

    edited = editor.patch(
        f"{TASKS}/{task_id}", json={"title": "  Otro título (sample) ", "assignee_id": None}
    )
    assert edited.status_code == 200
    assert (edited.json()["title"], edited.json()["version"]) == (
        "Otro título (sample)",
        2,
    )

    assert transition(editor, task_id, "start").json()["status"] == "in_progress"
    finished = transition(editor, task_id, "finish")
    assert finished.status_code == 200
    assert (finished.json()["status"], finished.json()["completed_on"]) == (
        "done",
        TODAY.isoformat(),
    )
    board = editor.get(TASKS).json()
    assert [t["id"] for t in board["columns"]["done_this_week"]] == [task_id]

    reopened = transition(editor, task_id, "reopen")
    assert reopened.status_code == 200
    assert (reopened.json()["status"], reopened.json()["completed_on"]) == (
        "in_progress",
        None,
    )
    assert transition(editor, task_id, "return").json()["status"] == "todo"

    discarded = create(editor, title="Descartada (sample)").json()
    assert transition(editor, discarded["id"], "discard", REASON).json()["status"] == "discarded"

    second = create(editor, title="Segunda tarea (sample)").json()
    assert editor.put(WIP_LIMIT, json={"limit": 1}).status_code == 200
    assert transition(editor, task_id, "start").status_code == 200
    assert transition(editor, second["id"], "start").status_code == 200
    board = editor.get(TASKS).json()
    assert (board["wip_limit"], board["over_limit"]) == (1, True)
    assert len(board["columns"]["in_progress"]) == 2
    assert [t["id"] for t in board["columns"]["todo"]] == []

    assert audit_trail(url, "task") == [
        ("create", "ok", 1, "task"),
        ("update", "ok", 2, "task"),
        ("start", "ok", 3, "task"),
        ("finish", "ok", 4, "task"),
        ("reopen", "ok", 5, "task"),
        ("return", "ok", 6, "task"),
        ("create", "ok", 1, "task"),
        ("discard", "ok", 2, "task"),
        ("create", "ok", 1, "task"),
        ("start", "ok", 7, "task"),
        ("start", "ok", 2, "task"),
    ]
    assert rows(url, "SELECT DISTINCT user_id FROM audit_events") == [(USER,)]


def test_commitments_over_http_with_audit_and_idempotency(url, client_for):
    editor = client_for(url)
    task = create(editor).json()
    task_id = task["id"]

    committed = editor.put(f"{TASKS}/{task_id}/commitments/{WEEK.isoformat()}")
    assert committed.status_code == 200
    first = committed.json()
    assert (first["week_start"], first["active"], first["fulfilled"], first["version"]) == (
        WEEK.isoformat(),
        True,
        False,
        1,
    )
    repeated = editor.put(f"{TASKS}/{task_id}/commitments/{WEEK.isoformat()}")
    assert repeated.status_code == 200
    assert repeated.json() == first

    next_week = NEXT_WEEK.isoformat()
    second = editor.put(f"{TASKS}/{task_id}/commitments/{next_week}").json()
    assert second["week_start"] == next_week

    withdrawn = editor.delete(f"{TASKS}/{task_id}/commitments/{next_week}")
    assert withdrawn.status_code == 200
    assert withdrawn.json()["active"] is False
    assert withdrawn.json()["withdrawn_at"] is not None
    assert withdrawn.json()["version"] == 2

    recommitted = editor.put(f"{TASKS}/{task_id}/commitments/{next_week}")
    assert recommitted.status_code == 200
    assert (
        recommitted.json()["id"],
        recommitted.json()["active"],
        recommitted.json()["withdrawn_at"],
        recommitted.json()["version"],
    ) == (second["id"], True, None, 3)

    too_early = editor.put(
        f"{TASKS}/{task_id}/commitments/{next_week}/miss-cause",
        json={"cause": CAUSE},
    )
    assert too_early.status_code == 409
    assert too_early.json()["detail"]["code"] == "miss_cause_too_early"

    assert audit_trail(url, "task_commitment") == [
        ("commit", "ok", 1, "task_commitment"),
        ("commit", "ok", 1, "task_commitment"),
        ("withdraw", "ok", 2, "task_commitment"),
        ("recommit", "ok", 3, "task_commitment"),
        ("miss_cause", "rejected", 3, "task_commitment"),
    ]


def test_a_miss_cause_from_friday_is_recorded_and_fulfilled_is_rejected(url, client_for):
    editor = client_for(url)
    task_id = create(editor).json()["id"]
    insert_commitment(url, task_id, PREVIOUS_WEEK)

    recorded = editor.put(
        f"{TASKS}/{task_id}/commitments/{PREVIOUS_WEEK.isoformat()}/miss-cause",
        json={"cause": f" {CAUSE} "},
    )
    assert recorded.status_code == 200
    assert recorded.json()["miss_cause"] == CAUSE
    assert recorded.json()["cause_recorded_by"] == USER
    assert recorded.json()["cause_recorded_at"] is not None
    assert recorded.json()["version"] == 2
    assert rows(
        url,
        "SELECT miss_cause, cause_recorded_by, version FROM task_commitments "
        "WHERE task_id = %s::uuid",
        (task_id,),
    ) == [(CAUSE, USER, 2)]

    done_id = insert_task(url, status="done", completed_on=PREVIOUS_WEEK + timedelta(days=2))
    insert_commitment(url, done_id, PREVIOUS_WEEK)
    fulfilled = editor.put(
        f"{TASKS}/{done_id}/commitments/{PREVIOUS_WEEK.isoformat()}/miss-cause",
        json={"cause": CAUSE},
    )
    assert fulfilled.status_code == 409
    assert fulfilled.json()["detail"]["code"] == "commitment_already_fulfilled"
    assert audit_trail(url, "task_commitment") == [
        ("miss_cause", "ok", 2, "task_commitment"),
        ("miss_cause", "rejected", 1, "task_commitment"),
    ]


def test_permissions_and_roles_over_real_postgres(url, client_for, owner):
    editor = client_for(url)
    task = create(editor).json()

    reader = client_for(url, role="administration")
    board = reader.get(TASKS)
    assert board.status_code == 200
    assert board.json()["permissions"] == {"can_edit": False, "can_edit_wip_limit": False}
    assert board.json()["columns"]["todo"][0]["permissions"] == {
        "can_edit": False,
        "actions": [],
        "can_commit_weeks": [],
    }

    refused_create = create(reader)
    refused_edit = reader.patch(f"{TASKS}/{task['id']}", json={"title": "Otro (sample)"})
    refused_limit = reader.put(WIP_LIMIT, json={"limit": 6})
    for response in (refused_create, refused_edit, refused_limit):
        assert response.status_code == 403
        assert response.json()["detail"]["code"] == "forbidden"
    assert rows(url, "SELECT wip_limit FROM projects WHERE code = %s", (CODE,)) == [(4,)]
    assert rows(url, "SELECT count(*) FROM project_tasks WHERE status <> 'todo'") == [(0,)]

    architect = client_for(url, role="architect")
    assert architect.put(WIP_LIMIT, json={"limit": 6}).status_code == 403
    assert create(architect).status_code == 201


@pytest.mark.parametrize(
    "week_start",
    ["2026-12-07", "not-a-date", "2026-12-16"],
)
def test_bad_dates_and_ids_never_500(url, client_for, week_start):
    editor = client_for(url)
    task_id = create(editor).json()["id"]

    response = editor.put(f"{TASKS}/{task_id}/commitments/{week_start}")
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "invalid_field"
    assert response.json()["detail"]["field"] == "week_start"

    garbage = editor.patch(f"{TASKS}/task-1", json={"title": "Otro (sample)"})
    assert garbage.status_code == 404
    assert garbage.json()["detail"]["code"] == "task_not_found"
    moved = transition(editor, "task-1", "start")
    assert moved.status_code == 404
    assert moved.json()["detail"]["code"] == "task_not_found"

    missing_week = editor.put(f"{TASKS}/{task_id}/commitments/{WEEK.isoformat()}")
    assert missing_week.status_code == 200
    unknown_task = editor.delete(f"{TASKS}/00000000-0000-0000-0000-000000000000/commitments/{WEEK}")
    assert unknown_task.status_code == 404
    assert unknown_task.json()["detail"]["code"] == "task_not_found"


def test_invalid_phase_and_unknown_project(url, client_for):
    editor = client_for(url)

    for phase in ("x", "8", "-1", "4.5"):
        response = editor.get(f"{TASKS}?phase={phase}")
        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "invalid_field"
        assert response.json()["detail"]["field"] == "phase"

    unknown = editor.get("/api/projects/PRY-2026-999/tasks")
    assert unknown.status_code == 404
    assert unknown.json()["detail"]["code"] == "project_not_found"


def test_another_study_is_isolated_and_changes_nothing(url, client_for, owner, foreign_member):
    editor = client_for(url)
    task = create(editor).json()
    editor.put(f"{TASKS}/{task['id']}/commitments/{WEEK.isoformat()}")

    outsider = client_for(url, study_id=STUDY_B)
    assert outsider.get(TASKS).status_code == 404
    assert create(outsider).status_code == 404
    assert outsider.get(f"/api/projects/{OTHER_CODE}/tasks").json()["detail"]["code"] == (
        "project_not_found"
    )
    assert outsider.put(WIP_LIMIT, json={"limit": 8}).status_code == 404
    assert outsider.put(f"{TASKS}/{task['id']}/commitments/{WEEK.isoformat()}").status_code == 404

    assert rows(url, "SELECT count(*) FROM project_tasks") == [(1,)]
    assert rows(url, "SELECT count(*) FROM task_commitments") == [(1,)]
    assert rows(url, "SELECT wip_limit FROM projects WHERE code = %s", (CODE,)) == [(4,)]
    assert rows(url, "SELECT count(*) FROM audit_events WHERE study_id = %s::uuid", (STUDY_B,)) == [
        (0,)
    ]


def test_the_assignee_must_be_a_member_of_the_same_study(url, client_for, foreign_member):
    response = create(client_for(url), assignee_id=foreign_member)

    assert response.status_code == 422
    assert response.json()["detail"] == {
        "code": "invalid_field",
        "message": response.json()["detail"]["message"],
        "field": "assignee_id",
    }
    assert rows(url, "SELECT count(*) FROM project_tasks") == [(0,)]
    assert audit_trail(url, "task") == [("create", "rejected", None, "task")]


def test_a_next_week_commitment_on_a_previous_phase_task_can_be_withdrawn(url, client_for):
    editor = client_for(url)
    task_id = insert_task(url, phase=3)
    insert_commitment(url, task_id, NEXT_WEEK)

    listed = editor.get(f"{TASKS}?phase=3").json()["columns"]["todo"][0]
    assert listed["permissions"]["can_commit_weeks"] == []
    assert listed["commitments"] == [
        {
            "week_start": NEXT_WEEK.isoformat(),
            "fulfilled": False,
            "miss_cause": None,
            "permissions": {"can_withdraw": True, "can_record_cause": False},
        }
    ]

    withdrawn = editor.delete(f"{TASKS}/{task_id}/commitments/{NEXT_WEEK.isoformat()}")

    assert withdrawn.status_code == 200
    assert withdrawn.json()["active"] is False
    after = editor.get(f"{TASKS}?phase=3").json()["columns"]["todo"][0]
    assert after["commitments"] == []


@pytest.mark.parametrize("action", ["", " ", "a\x00b", "\ud800", None, 123, "x" * 100_000])
def test_malformed_transition_actions_are_rejected_safely_and_audited(url, client_for, action):
    editor = client_for(url)
    task_id = create(editor).json()["id"]

    response = editor.post(
        f"{TASKS}/{task_id}/transitions",
        content=json.dumps({"action": action}),
        headers={"content-type": "application/json"},
    )

    assert 400 <= response.status_code < 500
    assert len(response.content) < 2000
    assert response.json()["detail"]["code"] == "invalid_transition"
    assert response.json()["detail"]["transition"] == "unknown"
    assert audit_trail(url, "task") == [
        ("create", "ok", 1, "task"),
        ("unknown", "rejected", 1, "task"),
    ]

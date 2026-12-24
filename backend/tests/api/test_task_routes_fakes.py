"""RGB-40 task board routes over the in-memory repositories: task columns by phase, weekly
commitments, miss causes and the WIP limit, with their permissions, validation errors and the
audit trail, with no database.

The board end to end against Postgres and RLS between studies stay in
`test_task_routes_postgres.py`.
"""

from dataclasses import replace
from datetime import date, datetime, timezone

import pytest

from backend.app.tasks.domain.commitment import Commitment
from backend.app.tasks.domain.task import Task, TaskStatus
from backend.tests.support.fake_app import STUDY_A, STUDY_B, USER, fake_client
from backend.tests.support.fake_tasks import FakeTasks
from backend.tests.support.in_memory import FakeDatabase

CODE = "PRY-2026-001"
TASKS = f"/api/projects/{CODE}/tasks"
WIP_LIMIT = f"/api/projects/{CODE}/wip-limit"
TITLE = "Revisar la memoria del proyecto (sample)"
REASON = "Ya no hace falta para el cliente (sample)"
CAUSE = "El cliente no envió la documentación (sample)"
WEEK = "2026-12-14"
NEXT_WEEK = "2026-12-21"
NOW = datetime(2026, 12, 16, 10, 0, tzinfo=timezone.utc)  # Wednesday
FRIDAY_NOW = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)

EDITORS = [
    "Socio",
    "Director",
    "Director de proyecto",
    "Líder técnico",
    "Arquitecto",
    "Colaborador de obra",
]


@pytest.fixture
def db():
    database = FakeDatabase()
    database.add_study(STUDY_A, "A (sample)")
    database.add_study(STUDY_B, "B (sample)")
    database.add_project(STUDY_A, CODE, phase=4, name="House (sample)")
    return database


@pytest.fixture
def owner(db):
    return db.add_member(STUDY_A)


@pytest.fixture
def foreign_member(db):
    return db.add_member(STUDY_B)


def client_for(db, *, role="project_director", clock=None, study_id=STUDY_A):
    return fake_client(
        db,
        clock=clock or (lambda: NOW),
        dev_study_id=study_id,
        dev_role=role,
        dev_user_id=USER,
    )


def seed_task(db, *, phase=4, status=TaskStatus.TODO, **changes):
    task = Task(
        id="",
        project_id="",
        phase=phase,
        title=TITLE,
        assignee_id=None,
        status=status,
        discard_reason=None,
        completed_on=None,
        created_by=USER,
        version=1,
    )
    task = replace(task, **changes)
    project = db.project_by_code(STUDY_A, CODE)
    return FakeTasks(db, STUDY_A).add_task(project.id, task)


def create(client, **changes):
    return client.post(TASKS, json={"title": TITLE, **changes})


def transition(client, task_id, action, reason=None):
    body = {"action": action} if reason is None else {"action": action, "reason": reason}
    return client.post(f"{TASKS}/{task_id}/transitions", json=body)


def seed_commitment(db, task, *, week_start=date(2026, 12, 14), **changes):
    commitment = Commitment(
        id="",
        project_id=task.project_id,
        task_id=task.id,
        week_start=week_start,
        committed_by=USER,
        committed_at=NOW,
        withdrawn_at=None,
        miss_cause=None,
        cause_recorded_by=None,
        cause_recorded_at=None,
        version=1,
    )
    saved = FakeTasks(db, STUDY_A).add_commitment(task.project_id, replace(commitment, **changes))
    return db.task_commitments[saved.id]


def audit_trail(db, entity=None):
    return [
        (event.entity, event.action, event.outcome.value, event.version)
        for event in db.audit_events
        if entity is None or event.entity == entity
    ]


class TestBoard:
    def test_an_editor_reads_the_current_phase_board(self, db):
        board = client_for(db).get(TASKS).json()

        assert (
            board["phase"],
            board["current_phase"],
            board["week_start"],
            board["wip_limit"],
            board["over_limit"],
        ) == (4, 4, WEEK, 4, False)
        assert board["columns"] == {"todo": [], "in_progress": [], "done_this_week": []}
        assert board["commitment"] == {"total": 0, "fulfilled": 0}
        assert board["pending_causes"] == []
        assert board["permissions"] == {"can_edit": True, "can_edit_wip_limit": True}

    def test_a_reader_without_edition_sees_no_actions(self, db, owner):
        task = create(client_for(db), assignee_id=owner).json()

        board = client_for(db, role="administration").get(TASKS).json()

        assert board["permissions"] == {"can_edit": False, "can_edit_wip_limit": False}
        assert board["columns"]["todo"][0]["id"] == task["id"]
        assert board["columns"]["todo"][0]["permissions"] == {
            "can_edit": False,
            "actions": [],
            "can_commit_weeks": [],
        }

    def test_a_previous_phase_is_shown_read_only_and_a_future_phase_empty(self, db):
        old = seed_task(db, phase=3)
        current = create(client_for(db)).json()

        previous = client_for(db).get(f"{TASKS}?phase=3").json()
        future = client_for(db).get(f"{TASKS}?phase=5").json()

        assert (previous["phase"], previous["current_phase"]) == (3, 4)
        assert [t["id"] for t in previous["columns"]["todo"]] == [old.id]
        assert previous["permissions"]["can_edit"] is False
        assert previous["columns"]["todo"][0]["permissions"] == {
            "can_edit": False,
            "actions": [],
            "can_commit_weeks": [],
        }
        assert (future["phase"], future["columns"]) == (
            5,
            {"todo": [], "in_progress": [], "done_this_week": []},
        )
        assert current["id"]

    @pytest.mark.parametrize("phase", ["x", "8", "-1", "4.5"])
    def test_an_invalid_phase_is_422_and_not_a_crash(self, db, phase):
        response = client_for(db).get(f"{TASKS}?phase={phase}")

        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "invalid_field"
        assert response.json()["detail"]["field"] == "phase"

    def test_the_columns_exclude_discarded_and_old_done_tasks(self, db):
        editor = client_for(db)
        todo = create(editor).json()
        in_progress = create(editor, title="Preparar el plano (sample)").json()
        transition(editor, in_progress["id"], "start")
        done_today = create(editor, title="Llamar al cliente (sample)").json()
        transition(editor, done_today["id"], "start")
        transition(editor, done_today["id"], "finish")
        discarded = create(editor, title="Tarea descartada (sample)").json()
        transition(editor, discarded["id"], "discard", REASON)
        seed_task(db, status=TaskStatus.DONE, completed_on=date(2026, 12, 9))

        board = editor.get(TASKS).json()

        assert [t["id"] for t in board["columns"]["todo"]] == [todo["id"]]
        assert [t["id"] for t in board["columns"]["in_progress"]] == [in_progress["id"]]
        assert [t["id"] for t in board["columns"]["done_this_week"]] == [done_today["id"]]
        assert board["columns"]["done_this_week"][0]["permissions"]["actions"] == ["reopen"]

    def test_the_week_uses_the_injected_studio_clock(self, db):
        moment = datetime(2027, 1, 3, 22, 59, tzinfo=timezone.utc)  # Sunday in Madrid

        board = client_for(db, clock=lambda: moment).get(TASKS).json()

        assert board["week_start"] == "2026-12-28"

    def test_a_previous_phase_task_is_read_only_even_when_the_phase_is_requested(self, db):
        create(client_for(db))

        board = client_for(db).get(f"{TASKS}?phase=5").json()

        assert board["permissions"]["can_edit"] is False

    def test_an_unknown_project_is_404(self, db):
        response = client_for(db).get("/api/projects/PRY-2026-999/tasks")

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "project_not_found"

    def test_tasks_expose_current_and_next_week_commitments_and_committable_weeks(self, db):
        editor = client_for(db)
        task = create(editor).json()
        assert task["permissions"]["can_commit_weeks"] == [WEEK, NEXT_WEEK]

        assert editor.put(f"{TASKS}/{task['id']}/commitments/{WEEK}").status_code == 200
        next_week = editor.put(f"{TASKS}/{task['id']}/commitments/{NEXT_WEEK}")
        assert next_week.status_code == 200

        board = editor.get(TASKS).json()
        listed = board["columns"]["todo"][0]
        assert listed["permissions"]["can_commit_weeks"] == []
        assert listed["commitments"] == [
            {
                "week_start": WEEK,
                "fulfilled": False,
                "miss_cause": None,
                "permissions": {"can_withdraw": True, "can_record_cause": False},
            },
            {
                "week_start": NEXT_WEEK,
                "fulfilled": False,
                "miss_cause": None,
                "permissions": {"can_withdraw": True, "can_record_cause": False},
            },
        ]

        assert editor.delete(f"{TASKS}/{task['id']}/commitments/{WEEK}").status_code == 200
        board = editor.get(TASKS).json()
        listed = board["columns"]["todo"][0]
        assert listed["permissions"]["can_commit_weeks"] == [WEEK]
        assert [item["week_start"] for item in listed["commitments"]] == [NEXT_WEEK]

        friday = client_for(db, clock=lambda: FRIDAY_NOW)
        friday_board = friday.get(TASKS).json()
        assert friday_board["columns"]["todo"][0]["commitments"] == [
            {
                "week_start": NEXT_WEEK,
                "fulfilled": False,
                "miss_cause": None,
                "permissions": {"can_withdraw": True, "can_record_cause": False},
            }
        ]

    def test_commitments_mark_withdrawal_closed_and_cause_open_from_friday(self, db):
        wednesday = client_for(db)
        task = create(wednesday).json()
        wednesday.put(f"{TASKS}/{task['id']}/commitments/{WEEK}")

        friday = client_for(db, clock=lambda: FRIDAY_NOW)
        friday.put(f"{TASKS}/{task['id']}/commitments/{WEEK}/miss-cause", json={"cause": CAUSE})
        listed = friday.get(TASKS).json()["columns"]["todo"][0]

        assert listed["permissions"]["can_commit_weeks"] == [NEXT_WEEK]
        assert listed["commitments"][0]["miss_cause"] == CAUSE
        assert listed["commitments"][0]["permissions"] == {
            "can_withdraw": False,
            "can_record_cause": True,
        }

    def test_over_limit_is_false_when_a_previous_phase_is_requested(self, db):
        editor = client_for(db)
        seed_task(db, phase=3)
        for index in range(5):
            task = create(editor, title=f"Tarea {index} (sample)").json()
            transition(editor, task["id"], "start")

        current = editor.get(TASKS).json()
        previous = editor.get(f"{TASKS}?phase=3").json()

        assert current["over_limit"] is True
        assert previous["over_limit"] is False


class TestTasks:
    def test_an_editor_creates_a_todo_task_in_the_current_phase(self, db, owner):
        response = create(client_for(db), assignee_id=owner)

        assert response.status_code == 201
        task = response.json()
        assert (
            task["phase"],
            task["title"],
            task["assignee_id"],
            task["status"],
            task["version"],
            task["created_by"],
        ) == (4, TITLE, owner, "todo", 1, USER)
        assert task["permissions"] == {
            "can_edit": True,
            "actions": ["start", "discard"],
            "can_commit_weeks": [WEEK, NEXT_WEEK],
        }
        assert task["commitments"] == []
        assert audit_trail(db, "task") == [("task", "create", "ok", 1)]

    @pytest.mark.parametrize("field", ["title", "assignee_id"])
    def test_invalid_task_data_is_422_and_audited(self, db, field):
        body = {"title": TITLE, field: "   " if field == "title" else "not-a-member"}

        response = client_for(db).post(TASKS, json=body)

        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "invalid_field"
        assert response.json()["detail"]["field"] == field
        assert audit_trail(db, "task") == [("task", "create", "rejected", None)]

    def test_the_assignee_must_be_a_member_of_the_study(self, db, foreign_member):
        creator = db.add_member(STUDY_A, "revoked")

        for member in (foreign_member, creator):
            response = create(client_for(db), assignee_id=member)
            assert response.status_code == 422
            assert response.json()["detail"]["field"] == "assignee_id"
        assert db.project_tasks == {}

    def test_a_non_editor_is_403_and_audited(self, db):
        response = create(client_for(db, role="administration"))

        assert response.status_code == 403
        assert response.json()["detail"]["code"] == "forbidden"
        assert response.json()["detail"]["allowed"] == EDITORS
        assert audit_trail(db, "task") == [("task", "create", "rejected", None)]

    def test_a_task_can_be_edited_and_each_rejection_is_audited(self, db, owner):
        editor = client_for(db)
        task = create(editor).json()

        edited = editor.patch(
            f"{TASKS}/{task['id']}", json={"title": "  Otro título (sample) ", "assignee_id": owner}
        )

        assert edited.status_code == 200
        assert (edited.json()["title"], edited.json()["assignee_id"], edited.json()["version"]) == (
            "Otro título (sample)",
            owner,
            2,
        )
        assert audit_trail(db, "task") == [("task", "create", "ok", 1), ("task", "update", "ok", 2)]

    def test_a_done_task_is_locked_and_an_old_phase_task_is_read_only(self, db):
        editor = client_for(db)
        task = create(editor).json()
        transition(editor, task["id"], "start")
        transition(editor, task["id"], "finish")
        old = seed_task(db, phase=3)

        locked = editor.patch(f"{TASKS}/{task['id']}", json={"title": "Otro (sample)"})
        read_only = editor.patch(f"{TASKS}/{old.id}", json={"title": "Otro (sample)"})

        assert locked.status_code == 409
        assert locked.json()["detail"]["code"] == "task_locked"
        assert read_only.status_code == 409
        assert read_only.json()["detail"]["code"] == "task_read_only"
        assert [e[1] for e in audit_trail(db, "task")[-2:]] == ["update", "update"]
        assert [e[2] for e in audit_trail(db, "task")[-2:]] == ["rejected", "rejected"]

    def test_non_editor_cannot_edit_or_transition(self, db):
        task = create(client_for(db)).json()
        reader = client_for(db, role="administration")

        edited = reader.patch(f"{TASKS}/{task['id']}", json={"title": "Otro (sample)"})
        moved = transition(reader, task["id"], "start")

        assert edited.status_code == 403
        assert moved.status_code == 403
        assert audit_trail(db, "task") == [
            ("task", "create", "ok", 1),
            ("task", "update", "rejected", 1),
            ("task", "start", "rejected", 1),
        ]

    def test_transitions_and_reopen_in_the_same_week(self, db):
        editor = client_for(db)
        task = create(editor).json()

        started = transition(editor, task["id"], "start")
        assert started.status_code == 200
        assert started.json()["status"] == "in_progress"
        assert started.json()["permissions"]["actions"] == ["finish", "return", "discard"]

        returned = transition(editor, task["id"], "return")
        assert returned.json()["status"] == "todo"

        transition(editor, task["id"], "start")
        finished = transition(editor, task["id"], "finish")
        assert finished.status_code == 200
        assert (
            finished.json()["status"],
            finished.json()["completed_on"],
            finished.json()["permissions"],
        ) == (
            "done",
            "2026-12-16",
            {"can_edit": False, "actions": ["reopen"], "can_commit_weeks": []},
        )

        reopened = transition(editor, task["id"], "reopen")
        assert reopened.status_code == 200
        assert (reopened.json()["status"], reopened.json()["completed_on"]) == (
            "in_progress",
            None,
        )
        assert audit_trail(db, "task") == [
            ("task", "create", "ok", 1),
            ("task", "start", "ok", 2),
            ("task", "return", "ok", 3),
            ("task", "start", "ok", 4),
            ("task", "finish", "ok", 5),
            ("task", "reopen", "ok", 6),
        ]

    def test_reopen_is_refused_in_a_later_week(self, db):
        old = seed_task(
            db,
            status=TaskStatus.DONE,
            completed_on=date(2026, 12, 9),
            version=2,
        )

        response = transition(client_for(db), old.id, "reopen")

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "invalid_transition"
        assert audit_trail(db, "task") == [("task", "reopen", "rejected", 2)]

    def test_discard_requires_a_reason_and_is_audited(self, db):
        editor = client_for(db)
        task = create(editor).json()

        without_reason = transition(editor, task["id"], "discard")
        assert without_reason.status_code == 422
        assert without_reason.json()["detail"] == {
            "code": "invalid_field",
            "message": without_reason.json()["detail"]["message"],
            "field": "reason",
        }

        discarded = transition(editor, task["id"], "discard", REASON)
        assert discarded.status_code == 200
        assert (
            discarded.json()["status"],
            discarded.json()["discard_reason"],
            discarded.json()["version"],
        ) == ("discarded", REASON, 2)
        assert audit_trail(db, "task") == [
            ("task", "create", "ok", 1),
            ("task", "discard", "rejected", 1),
            ("task", "discard", "ok", 2),
        ]

    def test_discarded_tasks_are_terminal(self, db):
        editor = client_for(db)
        task = create(editor).json()
        transition(editor, task["id"], "discard", REASON)

        response = transition(editor, task["id"], "start")

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "invalid_transition"

    def test_an_unknown_or_non_uuid_task_is_404_without_audit(self, db):
        editor = client_for(db)

        missing = editor.patch(
            f"{TASKS}/00000000-0000-0000-0000-000000000000", json={"title": TITLE}
        )
        garbage = transition(editor, "task-1", "start")

        assert missing.status_code == 404
        assert missing.json()["detail"]["code"] == "task_not_found"
        assert garbage.status_code == 404
        assert garbage.json()["detail"]["code"] == "task_not_found"
        assert audit_trail(db, "task") == []


class TestCommitments:
    def test_committing_current_or_next_week_is_idempotent_and_audited(self, db):
        editor = client_for(db)
        task = create(editor).json()

        committed = editor.put(f"{TASKS}/{task['id']}/commitments/{WEEK}")
        assert committed.status_code == 200
        first = committed.json()
        assert (
            first["task_id"],
            first["week_start"],
            first["active"],
            first["fulfilled"],
            first["version"],
            first["committed_by"],
        ) == (task["id"], WEEK, True, False, 1, USER)

        repeated = editor.put(f"{TASKS}/{task['id']}/commitments/{WEEK}")
        assert repeated.status_code == 200
        assert repeated.json() == first

        next_week = editor.put(f"{TASKS}/{task['id']}/commitments/{NEXT_WEEK}")
        assert next_week.status_code == 200
        assert next_week.json()["week_start"] == NEXT_WEEK
        assert audit_trail(db, "task_commitment") == [
            ("task_commitment", "commit", "ok", 1),
            ("task_commitment", "commit", "ok", 1),
        ]

    @pytest.mark.parametrize("week_start", ["2026-12-07", "2026-12-28", "2026-12-16", "not-a-date"])
    def test_other_weeks_and_non_mondays_are_422_and_audited(self, db, week_start):
        editor = client_for(db)
        task = create(editor).json()

        response = editor.put(f"{TASKS}/{task['id']}/commitments/{week_start}")

        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "invalid_field"
        assert response.json()["detail"]["field"] == "week_start"
        assert audit_trail(db, "task_commitment") == [
            ("task_commitment", "commit", "rejected", None)
        ]

    @pytest.mark.parametrize("status", [TaskStatus.DONE, TaskStatus.DISCARDED])
    def test_done_and_discarded_tasks_cannot_be_committed(self, db, status):
        task = seed_task(
            db,
            status=status,
            completed_on=date(2026, 12, 16) if status is TaskStatus.DONE else None,
            discard_reason=REASON if status is TaskStatus.DISCARDED else None,
        )

        response = client_for(db).put(f"{TASKS}/{task.id}/commitments/{WEEK}")

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "task_not_committable"
        assert audit_trail(db, "task_commitment") == [
            ("task_commitment", "commit", "rejected", None)
        ]

    def test_a_previous_phase_task_cannot_be_committed(self, db):
        old = seed_task(db, phase=3)

        response = client_for(db).put(f"{TASKS}/{old.id}/commitments/{WEEK}")

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "task_read_only"

    def test_withdraw_before_friday_and_recommit_reuses_the_row(self, db):
        editor = client_for(db)
        task = create(editor).json()
        first = editor.put(f"{TASKS}/{task['id']}/commitments/{WEEK}").json()

        withdrawn = editor.delete(f"{TASKS}/{task['id']}/commitments/{WEEK}")
        assert withdrawn.status_code == 200
        assert withdrawn.json()["active"] is False
        assert withdrawn.json()["withdrawn_at"] == "2026-12-16T10:00:00+00:00"
        assert withdrawn.json()["version"] == 2

        again = editor.delete(f"{TASKS}/{task['id']}/commitments/{WEEK}")
        assert again.status_code == 409
        assert again.json()["detail"]["code"] == "commitment_not_active"

        recommitted = editor.put(f"{TASKS}/{task['id']}/commitments/{WEEK}")
        assert recommitted.status_code == 200
        assert (
            recommitted.json()["id"],
            recommitted.json()["active"],
            recommitted.json()["withdrawn_at"],
            recommitted.json()["version"],
        ) == (first["id"], True, None, 3)
        assert audit_trail(db, "task_commitment") == [
            ("task_commitment", "commit", "ok", 1),
            ("task_commitment", "withdraw", "ok", 2),
            ("task_commitment", "withdraw", "rejected", 2),
            ("task_commitment", "recommit", "ok", 3),
        ]

    def test_a_next_week_commitment_of_a_previous_phase_task_can_be_withdrawn(self, db):
        editor = client_for(db)
        task = seed_task(db, phase=3)
        seed_commitment(db, task, week_start=date(2026, 12, 21))

        board = editor.get(f"{TASKS}?phase=3").json()
        listed = board["columns"]["todo"][0]
        assert listed["permissions"]["can_commit_weeks"] == []
        assert listed["commitments"] == [
            {
                "week_start": NEXT_WEEK,
                "fulfilled": False,
                "miss_cause": None,
                "permissions": {"can_withdraw": True, "can_record_cause": False},
            }
        ]

        withdrawn = editor.delete(f"{TASKS}/{task.id}/commitments/{NEXT_WEEK}")

        assert withdrawn.status_code == 200
        assert withdrawn.json()["active"] is False
        after = editor.get(f"{TASKS}?phase=3").json()["columns"]["todo"][0]
        assert after["commitments"] == []
        assert audit_trail(db, "task_commitment")[-1] == (
            "task_commitment",
            "withdraw",
            "ok",
            2,
        )

    def test_withdrawal_is_closed_from_friday(self, db):
        wednesday = client_for(db)
        task = create(wednesday).json()
        wednesday.put(f"{TASKS}/{task['id']}/commitments/{WEEK}")

        friday = client_for(db, clock=lambda: FRIDAY_NOW)
        response = friday.delete(f"{TASKS}/{task['id']}/commitments/{WEEK}")

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "withdrawal_closed"
        assert audit_trail(db, "task_commitment") == [
            ("task_commitment", "commit", "ok", 1),
            ("task_commitment", "withdraw", "rejected", 1),
        ]

    def test_missing_commitment_and_non_monday_are_404_and_422(self, db):
        editor = client_for(db)
        task = create(editor).json()

        missing = editor.delete(f"{TASKS}/{task['id']}/commitments/{WEEK}")
        not_monday = editor.delete(f"{TASKS}/{task['id']}/commitments/2026-12-16")
        unknown_task = editor.delete(f"{TASKS}/not-a-uuid/commitments/{WEEK}")

        assert missing.status_code == 404
        assert missing.json()["detail"]["code"] == "commitment_not_found"
        assert not_monday.status_code == 422
        assert not_monday.json()["detail"]["field"] == "week_start"
        assert unknown_task.status_code == 404
        assert unknown_task.json()["detail"]["code"] == "task_not_found"

    def test_miss_cause_from_friday_is_recorded_and_kept_when_later_finished(self, db):
        wednesday = client_for(db)
        task = create(wednesday).json()
        transition(wednesday, task["id"], "start")
        friday = client_for(db, clock=lambda: FRIDAY_NOW)
        friday.put(f"{TASKS}/{task['id']}/commitments/{WEEK}")

        too_early = wednesday.put(
            f"{TASKS}/{task['id']}/commitments/{WEEK}/miss-cause", json={"cause": CAUSE}
        )
        assert too_early.status_code == 409
        assert too_early.json()["detail"]["code"] == "miss_cause_too_early"

        recorded = friday.put(
            f"{TASKS}/{task['id']}/commitments/{WEEK}/miss-cause", json={"cause": f" {CAUSE} "}
        )
        assert recorded.status_code == 200
        assert (
            recorded.json()["miss_cause"],
            recorded.json()["cause_recorded_by"],
            recorded.json()["cause_recorded_at"],
            recorded.json()["version"],
        ) == (CAUSE, USER, "2026-12-18T10:00:00+00:00", 2)

        board = friday.get(TASKS).json()
        assert board["pending_causes"] == []
        assert board["commitment"] == {"total": 1, "fulfilled": 0}

        transition(friday, task["id"], "finish")
        board = friday.get(TASKS).json()
        assert board["commitment"] == {"total": 1, "fulfilled": 1}
        stored = next(iter(db.task_commitments.values()))
        assert stored.miss_cause == CAUSE

        again = friday.put(
            f"{TASKS}/{task['id']}/commitments/{WEEK}/miss-cause", json={"cause": CAUSE}
        )
        assert again.status_code == 409
        assert again.json()["detail"]["code"] == "commitment_already_fulfilled"
        assert audit_trail(db, "task_commitment") == [
            ("task_commitment", "commit", "ok", 1),
            ("task_commitment", "miss_cause", "rejected", 1),
            ("task_commitment", "miss_cause", "ok", 2),
            ("task_commitment", "miss_cause", "rejected", 2),
        ]

    def test_a_withdrawn_commitment_does_not_accept_a_miss_cause(self, db):
        wednesday = client_for(db)
        task = create(wednesday).json()
        assert wednesday.put(f"{TASKS}/{task['id']}/commitments/{WEEK}").status_code == 200
        assert wednesday.delete(f"{TASKS}/{task['id']}/commitments/{WEEK}").status_code == 200
        friday = client_for(db, clock=lambda: FRIDAY_NOW)

        response = friday.put(
            f"{TASKS}/{task['id']}/commitments/{WEEK}/miss-cause", json={"cause": CAUSE}
        )

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "commitment_not_active"

    def test_pending_causes_lists_active_unfulfilled_commitments_from_friday(self, db):
        wednesday = client_for(db)
        friday = client_for(db, clock=lambda: FRIDAY_NOW)
        task = create(friday).json()
        friday.put(f"{TASKS}/{task['id']}/commitments/{WEEK}")
        fulfilled = create(wednesday, title="Otra (sample)").json()
        wednesday.put(f"{TASKS}/{fulfilled['id']}/commitments/{WEEK}")
        transition(friday, fulfilled["id"], "start")
        transition(friday, fulfilled["id"], "finish")
        withdrawn_task = create(wednesday, title="Descartada (sample)").json()
        wednesday.put(f"{TASKS}/{withdrawn_task['id']}/commitments/{WEEK}")
        assert (
            wednesday.delete(f"{TASKS}/{withdrawn_task['id']}/commitments/{WEEK}").status_code
            == 200
        )

        board = friday.get(TASKS).json()

        assert [c["task_id"] for c in board["pending_causes"]] == [task["id"]]
        pending = board["pending_causes"][0]
        assert (
            pending["task_title"],
            pending["task_phase"],
            pending["task_status"],
            pending["can_record_cause"],
        ) == (TITLE, 4, "todo", True)
        assert board["commitment"] == {"total": 2, "fulfilled": 1}

        reader = client_for(db, role="administration", clock=lambda: FRIDAY_NOW)
        reader_pending = reader.get(TASKS).json()["pending_causes"][0]
        assert reader_pending["task_id"] == task["id"]
        assert reader_pending["can_record_cause"] is False

    def test_an_invalid_miss_cause_is_422_and_audited(self, db):
        friday = client_for(db, clock=lambda: FRIDAY_NOW)
        task = create(friday).json()
        friday.put(f"{TASKS}/{task['id']}/commitments/{WEEK}")

        response = friday.put(
            f"{TASKS}/{task['id']}/commitments/{WEEK}/miss-cause", json={"cause": "  "}
        )

        assert response.status_code == 422
        assert response.json()["detail"]["field"] == "cause"
        assert audit_trail(db, "task_commitment")[-1] == (
            "task_commitment",
            "miss_cause",
            "rejected",
            1,
        )


class TestWipLimit:
    @pytest.mark.parametrize("role", ["partner", "director", "project_director"])
    def test_management_and_the_project_director_set_the_limit(self, db, role):
        response = client_for(db, role=role).put(WIP_LIMIT, json={"limit": 6})

        assert response.status_code == 200
        assert response.json() == {"wip_limit": 6}
        assert db.project_by_code(STUDY_A, CODE).wip_limit == 6
        event = db.audit_events[-1]
        assert (event.entity, event.entity_id, event.action) == (
            "project",
            db.project_by_code(STUDY_A, CODE).id,
            "edit_wip_limit",
        )
        assert event.old_value == {"wip_limit": 4}
        assert event.new_value == {"wip_limit": 6}

    def test_an_editor_without_that_authority_is_403(self, db):
        response = client_for(db, role="architect").put(WIP_LIMIT, json={"limit": 6})

        assert response.status_code == 403
        assert response.json()["detail"]["code"] == "forbidden"
        assert db.project_by_code(STUDY_A, CODE).wip_limit == 4
        assert audit_trail(db) == [("project", "edit_wip_limit", "rejected", None)]

    @pytest.mark.parametrize("limit", [0, 21, -1, "4", 4.5, None])
    def test_the_limit_must_be_an_integer_between_1_and_20(self, db, limit):
        response = client_for(db).put(WIP_LIMIT, json={"limit": limit})

        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "invalid_field"
        assert response.json()["detail"]["field"] == "limit"

    def test_exceeding_the_limit_warns_without_blocking(self, db):
        editor = client_for(db)
        editor.put(WIP_LIMIT, json={"limit": 1})
        first = create(editor).json()
        second = create(editor, title="Otra tarea (sample)").json()

        transition(editor, first["id"], "start")
        transition(editor, second["id"], "start")

        board = editor.get(TASKS).json()
        assert (board["wip_limit"], board["over_limit"]) == (1, True)
        assert len(board["columns"]["in_progress"]) == 2

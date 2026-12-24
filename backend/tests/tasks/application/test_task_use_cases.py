"""Task board use cases (RGB-40) with simulated ports: permissions, phases and auditing.

Names fixed here (`backend.app.tasks.application.*`):
- `view`: `TaskView`, `TaskResult`, `BoardView`.
- `list_tasks.ListTasks(repo, roles, clock).read(context, code, phase=None) -> BoardView`
- `create_task.CreateTask(repo, roles, audit_log, clock).execute(context, code, data) -> TaskResult`
- `edit_task.EditTask(repo, roles, audit_log, clock)`
  `.execute(context, code, task_id, fields) -> TaskResult`
- `transition_task.TransitionTask(repo, roles, audit_log, clock)`
  `.execute(context, code, task_id, action, reason=None) -> TaskResult`
"""

from dataclasses import replace
from datetime import date, datetime, timezone
from unittest.mock import create_autospec

import pytest

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.access.domain.project_roles import ProjectRole
from backend.app.audit.domain.event import Outcome
from backend.app.audit.domain.ports import AuditLog
from backend.app.tasks.application.create_task import CreateTask
from backend.app.tasks.application.edit_task import EditTask
from backend.app.tasks.application.list_tasks import ListTasks
from backend.app.tasks.application.transition_task import TransitionTask
from backend.app.tasks.application.view import TaskView
from backend.app.tasks.domain.errors import (
    Forbidden,
    InvalidField,
    InvalidTransition,
    ProjectNotFound,
    TaskLocked,
    TaskNotFound,
    TaskReadOnly,
)
from backend.app.tasks.domain.ports import TaskRepository
from backend.app.tasks.domain.task import TaskStatus
from backend.tests.tasks.application.support import (
    ASSIGNEE,
    CODE,
    EDITOR,
    NOW,
    PROJECT,
    REASON,
    TITLE,
    TODAY,
    WEEK,
    a_commitment,
    a_context,
    a_task,
    events,
    fixed_clock,
    rejected,
    task_data,
)

NON_EDITORS = [frozenset(), frozenset({ProjectRole.LICENSED_SIGNATORY})]


@pytest.fixture
def repo():
    repository = create_autospec(TaskRepository, spec_set=True, instance=True)
    repository.get_project.return_value = PROJECT
    repository.is_member.return_value = True
    repository.list_tasks.return_value = []
    repository.list_commitments.return_value = []
    repository.add_task.side_effect = lambda project_id, task: replace(task, id="task-1")
    return repository


@pytest.fixture
def roles():
    reader = create_autospec(ProjectRoleReader, spec_set=True, instance=True)
    reader.roles_of.return_value = EDITOR
    return reader


@pytest.fixture
def audit_log():
    return create_autospec(AuditLog, spec_set=True, instance=True)


class TestListTasks:
    def test_the_board_groups_the_current_phase_and_marks_previous_and_future_read_only(
        self, repo, roles
    ):
        repo.list_tasks.return_value = [
            a_task(TaskStatus.TODO),
            a_task(TaskStatus.IN_PROGRESS, id="task-2"),
            a_task(TaskStatus.DONE, id="task-3", completed_on=TODAY),
            a_task(TaskStatus.DISCARDED, id="task-4", discard_reason=REASON),
            a_task(TaskStatus.DONE, id="task-5", completed_on=date(2026, 12, 1)),
            a_task(TaskStatus.TODO, id="task-6", phase=3),
        ]

        board = ListTasks(repo, roles, fixed_clock()).read(a_context(), CODE)

        assert (board.phase, board.current_phase, board.week_start) == (4, 4, WEEK)
        assert [t.task.id for t in board.todo] == ["task-1"]
        assert [t.task.id for t in board.in_progress] == ["task-2"]
        assert [t.task.id for t in board.done_this_week] == ["task-3"]
        assert board.todo[0].permissions.can_edit is True
        assert board.permissions.can_edit is True

    def test_a_phase_can_be_requested_and_previous_phases_are_read_only(self, repo, roles):
        repo.list_tasks.return_value = [a_task(TaskStatus.TODO, phase=3, id="old")]

        previous = ListTasks(repo, roles, fixed_clock()).read(a_context(), CODE, phase=3)
        future = ListTasks(repo, roles, fixed_clock()).read(a_context(), CODE, phase=5)

        assert (previous.phase, len(previous.todo)) == (3, 1)
        assert previous.permissions.can_edit is False
        assert previous.todo[0].permissions.can_edit is False
        assert future.phase == 5
        assert (future.todo, future.in_progress, future.done_this_week) == ([], [], [])

    @pytest.mark.parametrize("phase", [-1, 8, "4", True])
    def test_an_invalid_phase_is_a_field_error(self, repo, roles, phase):
        with pytest.raises(InvalidField) as raised:
            ListTasks(repo, roles, fixed_clock()).read(a_context(), CODE, phase=phase)

        assert raised.value.field == "phase"

    def test_the_wip_limit_warns_without_blocking(self, repo, roles):
        repo.list_tasks.return_value = [
            a_task(TaskStatus.IN_PROGRESS, id=f"t{i}") for i in range(3)
        ]

        board = ListTasks(repo, roles, fixed_clock()).read(a_context(), CODE)

        assert (board.wip_limit, board.over_limit) == (2, True)
        assert len(board.in_progress) == 3

    def test_the_weekly_commitment_counts_and_pending_causes(self, repo, roles):
        tasks = [
            a_task(TaskStatus.DONE, id="task-1", completed_on=date(2026, 12, 15)),
            a_task(TaskStatus.DONE, id="task-2", completed_on=date(2026, 12, 1)),
            a_task(TaskStatus.TODO, id="task-3"),
            a_task(TaskStatus.TODO, id="task-4", phase=3),
        ]
        repo.list_tasks.return_value = tasks
        repo.list_commitments.return_value = [
            a_commitment(id="c1", task_id="task-1"),
            a_commitment(id="c2", task_id="task-2"),
            a_commitment(id="c3", task_id="task-3"),
            a_commitment(id="c4", task_id="task-3", week_start=date(2026, 12, 21)),
            a_commitment(id="c5", task_id="task-4"),
            a_commitment(id="c6", task_id="task-3", week_start=date(2026, 12, 7)),
        ]
        saturday = datetime(2026, 12, 19, 10, 0, tzinfo=timezone.utc)

        board = ListTasks(repo, roles, fixed_clock(saturday)).read(a_context(), CODE)

        assert (board.commitment_total, board.commitment_fulfilled) == (3, 2)
        assert [(c.commitment.id, c.commitment.week_start) for c in board.pending_causes] == [
            ("c6", date(2026, 12, 7)),
            ("c3", WEEK),
            ("c5", WEEK),
        ]

    def test_each_task_carries_its_active_current_and_next_week_commitments(self, repo, roles):
        repo.list_tasks.return_value = [a_task(id="task-1")]
        repo.list_commitments.return_value = [
            a_commitment(id="c-current", task_id="task-1"),
            a_commitment(id="c-next", task_id="task-1", week_start=date(2026, 12, 21)),
            a_commitment(id="c-old", task_id="task-1", week_start=date(2026, 12, 7)),
            a_commitment(id="c-withdrawn", task_id="task-1", withdrawn_at=NOW),
        ]

        view = ListTasks(repo, roles, fixed_clock()).read(a_context(), CODE).todo[0]

        assert [
            (
                item.commitment.id,
                item.commitment.week_start,
                item.fulfilled,
                item.can_withdraw,
                item.can_record_cause,
            )
            for item in view.commitments
        ] == [
            ("c-current", WEEK, False, True, False),
            ("c-next", date(2026, 12, 21), False, True, False),
        ]

    def test_commitment_permissions_follow_the_clock_and_the_editor_role(self, repo, roles):
        repo.list_tasks.return_value = [
            a_task(TaskStatus.TODO, id="task-1"),
            a_task(TaskStatus.DONE, id="task-2", completed_on=date(2026, 12, 15)),
        ]
        repo.list_commitments.return_value = [
            a_commitment(id="c-current", task_id="task-1"),
            a_commitment(id="c-done", task_id="task-2"),
        ]
        friday = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)

        board = ListTasks(repo, roles, fixed_clock(friday)).read(a_context(), CODE)
        todo, done = board.todo[0], board.done_this_week[0]

        assert todo.permissions.can_commit_weeks == (date(2026, 12, 21),)
        assert todo.commitments[0].can_withdraw is False
        assert todo.commitments[0].can_record_cause is True
        assert done.permissions.can_commit_weeks == ()
        assert done.commitments[0].fulfilled is True
        assert done.commitments[0].can_record_cause is False

        roles.roles_of.return_value = frozenset()
        reader = ListTasks(repo, roles, fixed_clock(friday)).read(a_context(), CODE)
        assert reader.todo[0].permissions.can_commit_weeks == ()
        assert reader.todo[0].commitments[0].can_withdraw is False
        assert reader.todo[0].commitments[0].can_record_cause is False

    def test_a_withdrawn_week_can_be_committed_again_and_previous_phase_tasks_cannot(
        self, repo, roles
    ):
        repo.list_tasks.return_value = [
            a_task(TaskStatus.TODO, id="task-1"),
            a_task(TaskStatus.TODO, id="task-2", phase=3),
        ]
        repo.list_commitments.return_value = [
            a_commitment(id="c-current", task_id="task-1", withdrawn_at=NOW)
        ]

        board = ListTasks(repo, roles, fixed_clock()).read(a_context(), CODE)
        previous = ListTasks(repo, roles, fixed_clock()).read(a_context(), CODE, phase=3)

        assert board.todo[0].permissions.can_commit_weeks == (
            WEEK,
            date(2026, 12, 21),
        )
        assert board.todo[0].commitments == ()
        assert previous.todo[0].permissions.can_commit_weeks == ()

    def test_pending_causes_identify_the_task_and_whether_the_person_can_record(self, repo, roles):
        repo.list_tasks.return_value = [
            a_task(TaskStatus.TODO, id="task-1", phase=3, title="Tarea antigua (sample)")
        ]
        repo.list_commitments.return_value = [a_commitment(id="c1", task_id="task-1")]
        friday = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)

        editor = ListTasks(repo, roles, fixed_clock(friday)).read(a_context(), CODE)
        roles.roles_of.return_value = frozenset()
        reader = ListTasks(repo, roles, fixed_clock(friday)).read(a_context(), CODE)

        assert (editor.pending_causes[0].task_title, editor.pending_causes[0].task_phase) == (
            "Tarea antigua (sample)",
            3,
        )
        assert editor.pending_causes[0].task_status is TaskStatus.TODO
        assert editor.pending_causes[0].can_record_cause is True
        assert reader.pending_causes[0].can_record_cause is False

    def test_over_limit_is_false_when_another_phase_is_requested(self, repo, roles):
        repo.list_tasks.return_value = [
            a_task(TaskStatus.IN_PROGRESS, id=f"t{i}") for i in range(3)
        ] + [a_task(TaskStatus.TODO, id="old", phase=3)]

        current = ListTasks(repo, roles, fixed_clock()).read(a_context(), CODE)
        previous = ListTasks(repo, roles, fixed_clock()).read(a_context(), CODE, phase=3)

        assert current.over_limit is True
        assert previous.over_limit is False

    def test_pending_causes_are_empty_before_friday(self, repo, roles):
        repo.list_tasks.return_value = [a_task(TaskStatus.TODO)]
        repo.list_commitments.return_value = [a_commitment()]

        board = ListTasks(repo, roles, fixed_clock()).read(a_context(), CODE)

        assert board.pending_causes == []

    @pytest.mark.parametrize(
        ("moment", "week_start"),
        [
            pytest.param(
                datetime(2026, 3, 29, 23, 30, tzinfo=timezone.utc),
                date(2026, 3, 30),
                id="madrid summer time after DST starts",
            ),
            pytest.param(
                datetime(2026, 10, 25, 22, 30, tzinfo=timezone.utc),
                date(2026, 10, 19),
                id="madrid winter time on sunday night",
            ),
            pytest.param(
                datetime(2026, 10, 25, 23, 30, tzinfo=timezone.utc),
                date(2026, 10, 26),
                id="madrid winter time past midnight",
            ),
            pytest.param(
                datetime(2027, 1, 3, 22, 59, tzinfo=timezone.utc),
                date(2026, 12, 28),
                id="sunday 23:59 before the year changes",
            ),
            pytest.param(
                datetime(2027, 1, 3, 23, 0, tzinfo=timezone.utc),
                date(2027, 1, 4),
                id="monday 00:00 after the year changes",
            ),
        ],
    )
    def test_the_week_uses_the_studio_calendar(self, repo, roles, moment, week_start):
        board = ListTasks(repo, roles, fixed_clock(moment)).read(a_context(), CODE)

        assert board.week_start == week_start

    def test_the_reader_without_edition_sees_no_actions(self, repo, roles):
        repo.list_tasks.return_value = [a_task()]
        roles.roles_of.return_value = frozenset()

        board = ListTasks(repo, roles, fixed_clock()).read(a_context(), CODE)

        assert board.permissions.can_edit is False
        assert board.permissions.can_edit_wip_limit is False
        assert board.todo[0].permissions.can_edit is False
        assert board.todo[0].permissions.actions == ()

    def test_an_unknown_project_is_raised(self, repo, roles):
        repo.get_project.return_value = None

        with pytest.raises(ProjectNotFound):
            ListTasks(repo, roles, fixed_clock()).read(a_context(), CODE)


class TestCreateTask:
    def test_an_editor_records_a_todo_task_in_the_current_phase(self, repo, roles, audit_log):
        result = CreateTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, task_data()
        )

        assert result.error is None
        assert isinstance(result.task, TaskView)
        saved = result.task.task
        assert (saved.id, saved.phase, saved.status, saved.version) == (
            "task-1",
            4,
            TaskStatus.TODO,
            1,
        )
        assert (saved.title, saved.assignee_id, saved.created_by) == (TITLE, ASSIGNEE, "demo-user")
        repo.add_task.assert_called_once()
        (event,) = events(audit_log)
        assert (event.entity, event.entity_id, event.action, event.version, event.outcome) == (
            "task",
            "task-1",
            "create",
            1,
            Outcome.OK,
        )
        assert event.new_value == {
            "title": TITLE,
            "assignee_id": ASSIGNEE,
            "phase": 4,
            "status": "todo",
            "discard_reason": None,
            "completed_on": None,
        }

    def test_the_assignee_must_be_a_member_of_the_study(self, repo, roles, audit_log):
        repo.is_member.return_value = False

        result = CreateTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, task_data()
        )

        assert isinstance(result.error, InvalidField)
        assert result.error.field == "assignee_id"
        repo.add_task.assert_not_called()
        assert rejected(audit_log)[0].action == "create"

    def test_a_non_editor_is_rejected_and_audited(self, repo, roles, audit_log):
        roles.roles_of.return_value = frozenset()

        result = CreateTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, task_data()
        )

        assert isinstance(result.error, Forbidden)
        assert result.error.details()["allowed"] == [
            "Socio",
            "Director",
            "Director de proyecto",
            "Líder técnico",
            "Arquitecto",
            "Colaborador de obra",
        ]
        repo.add_task.assert_not_called()
        assert rejected(audit_log)[0].outcome is Outcome.REJECTED

    @pytest.mark.parametrize("data", [None, {}, {"title": " "}, {"title": "x" * 301}])
    def test_invalid_data_is_rejected_and_audited(self, repo, roles, audit_log, data):
        result = CreateTask(repo, roles, audit_log, fixed_clock()).execute(a_context(), CODE, data)

        assert isinstance(result.error, InvalidField)
        repo.add_task.assert_not_called()
        assert rejected(audit_log)

    def test_an_unknown_project_is_raised(self, repo, roles, audit_log):
        repo.get_project.return_value = None

        with pytest.raises(ProjectNotFound):
            CreateTask(repo, roles, audit_log, fixed_clock()).execute(
                a_context(), CODE, task_data()
            )


class TestEditTask:
    def test_an_editor_edits_the_title_and_the_assignee(self, repo, roles, audit_log):
        repo.get_task.return_value = a_task()

        result = EditTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", {"title": "Otro título (sample)", "assignee_id": None}
        )

        assert result.error is None
        assert (result.task.task.title, result.task.task.assignee_id) == (
            "Otro título (sample)",
            None,
        )
        assert result.task.task.version == 2
        repo.save_task.assert_called_once()
        (event,) = events(audit_log)
        assert (event.action, event.version) == ("update", 2)
        assert event.old_value == {"title": TITLE, "assignee_id": ASSIGNEE}
        assert event.new_value == {"title": "Otro título (sample)", "assignee_id": None}

    def test_a_previous_phase_task_is_read_only(self, repo, roles, audit_log):
        repo.get_task.return_value = a_task(phase=3)

        result = EditTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", {"title": "Otro (sample)"}
        )

        assert isinstance(result.error, TaskReadOnly)
        repo.save_task.assert_not_called()
        assert rejected(audit_log)

    @pytest.mark.parametrize("status", [TaskStatus.DONE, TaskStatus.DISCARDED])
    def test_done_and_discarded_tasks_are_locked(self, repo, roles, audit_log, status):
        repo.get_task.return_value = a_task(status, completed_on=TODAY)

        result = EditTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", {"title": "Otro (sample)"}
        )

        assert isinstance(result.error, TaskLocked)
        repo.save_task.assert_not_called()
        assert rejected(audit_log)

    def test_the_assignee_must_be_a_member(self, repo, roles, audit_log):
        repo.get_task.return_value = a_task()
        repo.is_member.return_value = False

        result = EditTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", {"assignee_id": "foreign"}
        )

        assert isinstance(result.error, InvalidField)
        assert result.error.field == "assignee_id"
        repo.save_task.assert_not_called()
        assert rejected(audit_log)

    def test_a_non_editor_is_rejected(self, repo, roles, audit_log):
        repo.get_task.return_value = a_task()
        roles.roles_of.return_value = frozenset()

        result = EditTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", {"title": "Otro (sample)"}
        )

        assert isinstance(result.error, Forbidden)
        assert rejected(audit_log)

    def test_an_unknown_task_is_raised(self, repo, roles, audit_log):
        repo.get_task.return_value = None

        with pytest.raises(TaskNotFound):
            EditTask(repo, roles, audit_log, fixed_clock()).execute(
                a_context(), CODE, "missing", {"title": "Otro (sample)"}
            )


class TestTransitionTask:
    def test_start_moves_the_task_and_audits_it(self, repo, roles, audit_log):
        repo.get_task.return_value = a_task()

        result = TransitionTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", "start"
        )

        assert result.error is None
        assert (result.task.task.status, result.task.task.version) == (
            TaskStatus.IN_PROGRESS,
            2,
        )
        repo.save_task.assert_called_once()
        (event,) = events(audit_log)
        assert (event.action, event.old_value, event.new_value, event.version) == (
            "start",
            {"status": "todo", "version": 1},
            {"status": "in_progress", "version": 2},
            2,
        )

    def test_finish_records_today_and_discard_requires_a_reason(self, repo, roles, audit_log):
        repo.get_task.return_value = a_task(TaskStatus.IN_PROGRESS)

        finished = TransitionTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", "finish"
        )
        assert finished.task.task.completed_on == TODAY
        assert finished.task.permissions.can_edit is False

        repo.get_task.return_value = a_task()
        no_reason = TransitionTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", "discard"
        )
        assert isinstance(no_reason.error, InvalidField)
        assert no_reason.error.field == "reason"

        discarded = TransitionTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", "discard", REASON
        )
        assert discarded.task.task.status is TaskStatus.DISCARDED
        assert discarded.task.task.discard_reason == REASON

    def test_an_invalid_transition_is_409_and_audited(self, repo, roles, audit_log):
        repo.get_task.return_value = a_task(TaskStatus.TODO)

        result = TransitionTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", "finish"
        )
        unknown = TransitionTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", "fly"
        )

        assert isinstance(result.error, InvalidTransition)
        assert isinstance(unknown.error, InvalidTransition)
        repo.save_task.assert_not_called()
        assert len(rejected(audit_log)) == 2

    def test_reopen_only_works_in_the_same_week(self, repo, roles, audit_log):
        finish_week = a_task(TaskStatus.DONE, completed_on=TODAY)
        repo.get_task.return_value = finish_week

        reopened = TransitionTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", "reopen"
        )
        assert reopened.task.task.status is TaskStatus.IN_PROGRESS
        assert reopened.task.task.completed_on is None

        repo.get_task.return_value = replace(finish_week, completed_on=date(2026, 12, 8))
        old = TransitionTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", "reopen"
        )
        assert isinstance(old.error, InvalidTransition)

    def test_a_previous_phase_task_is_read_only(self, repo, roles, audit_log):
        repo.get_task.return_value = a_task(phase=3)

        result = TransitionTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", "start"
        )

        assert isinstance(result.error, TaskReadOnly)
        assert rejected(audit_log)

    def test_a_non_editor_is_rejected_and_audited(self, repo, roles, audit_log):
        repo.get_task.return_value = a_task()
        roles.roles_of.return_value = frozenset()

        result = TransitionTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", "start"
        )

        assert isinstance(result.error, Forbidden)
        repo.save_task.assert_not_called()
        assert rejected(audit_log)[0].action == "start"

    def test_permission_is_checked_before_the_transition_is_validated(self, repo, roles, audit_log):
        repo.get_task.return_value = a_task()
        roles.roles_of.return_value = frozenset()

        invalid = TransitionTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", "finish"
        )
        unknown = TransitionTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", "fly"
        )

        assert isinstance(invalid.error, Forbidden)
        assert isinstance(unknown.error, Forbidden)
        assert [event.action for event in rejected(audit_log)] == ["finish", "unknown"]

    def test_an_unknown_task_is_raised(self, repo, roles, audit_log):
        repo.get_task.return_value = None

        with pytest.raises(TaskNotFound):
            TransitionTask(repo, roles, audit_log, fixed_clock()).execute(
                a_context(), CODE, "missing", "start"
            )

    @pytest.mark.parametrize("action", [None, "", " ", "a\x00b", "\ud800", "x" * 100_000])
    def test_an_invalid_action_is_audited_with_a_safe_label(self, repo, roles, audit_log, action):
        repo.get_task.return_value = a_task()

        result = TransitionTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", action
        )

        assert isinstance(result.error, InvalidTransition)
        assert result.error.transition == "unknown"
        assert rejected(audit_log)[0].action == "unknown"

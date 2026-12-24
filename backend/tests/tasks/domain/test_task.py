"""Tasks of a project's phase board (RGB-40): pure rules, no I/O, no AI.

Names fixed here: `backend.app.tasks.domain.task` with `Task`, `TaskStatus` (TODO, IN_PROGRESS,
DONE, DISCARDED), `TaskTransition` (START, FINISH, RETURN, REOPEN, DISCARD), `TaskPermissions`,
`allowed_transitions(task, today)`, `permissions_for(task, *, can_edit_project, current_phase,
today)`, `TITLE_LIMIT`, `REASON_LIMIT`. Errors in `backend.app.tasks.domain.errors`.
"""

from dataclasses import replace
from datetime import date

import pytest

from backend.app.tasks.domain.errors import InvalidField, InvalidTransition, TaskLocked
from backend.app.tasks.domain.task import (
    REASON_LIMIT,
    TITLE_LIMIT,
    Task,
    TaskStatus,
    TaskTransition,
    allowed_transitions,
    permissions_for,
)

TITLE = "Revisar la memoria del proyecto (sample)"
REASON = "Ya no hace falta para el cliente (sample)"
TODAY = date(2026, 12, 16)  # Wednesday


def a_task(status=TaskStatus.TODO, version=1, **changes):
    task = Task(
        id="task-1",
        project_id="project-1",
        phase=4,
        title=TITLE,
        assignee_id="member-1",
        status=status,
        discard_reason=None,
        completed_on=None,
        created_by="demo-user",
        version=version,
    )
    return replace(task, **changes)


def create(**changes):
    data = {
        "project_id": "project-1",
        "phase": 4,
        "title": TITLE,
        "assignee_id": "member-1",
        "created_by": "demo-user",
    }
    data.update(changes)
    return Task.create(**data)


class TestCreate:
    def test_a_new_task_is_todo_version_1_in_the_given_phase(self):
        task = create()

        assert (task.id, task.project_id, task.phase, task.status, task.version) == (
            "",
            "project-1",
            4,
            TaskStatus.TODO,
            1,
        )
        assert (task.title, task.assignee_id, task.created_by) == (TITLE, "member-1", "demo-user")
        assert (task.discard_reason, task.completed_on) == (None, None)

    def test_the_title_is_trimmed(self):
        assert create(title=f"  {TITLE}  ").title == TITLE

    @pytest.mark.parametrize("title", ["", "   ", None, 12])
    def test_the_title_is_required(self, title):
        with pytest.raises(InvalidField) as raised:
            create(title=title)

        assert raised.value.field == "title"

    def test_the_title_has_a_limit(self):
        with pytest.raises(InvalidField) as raised:
            create(title="x" * (TITLE_LIMIT + 1))

        assert raised.value.field == "title"
        assert create(title="x" * TITLE_LIMIT).title == "x" * TITLE_LIMIT

    def test_a_title_with_nul_is_invalid(self):
        with pytest.raises(InvalidField):
            create(title="Hola\x00mundo")

    @pytest.mark.parametrize("assignee", [None, "", "   "])
    def test_the_assignee_is_optional(self, assignee):
        assert create(assignee_id=assignee).assignee_id is None

    def test_the_assignee_is_trimmed(self):
        assert create(assignee_id="  member-1 ").assignee_id == "member-1"

    @pytest.mark.parametrize("phase", [-1, 8, "4", None, True])
    def test_the_phase_must_be_between_0_and_7(self, phase):
        with pytest.raises(InvalidField) as raised:
            create(phase=phase)

        assert raised.value.field == "phase"

    @pytest.mark.parametrize("created_by", ["", "   ", None])
    def test_the_creator_is_required(self, created_by):
        with pytest.raises(InvalidField):
            create(created_by=created_by)


class TestEdit:
    def test_the_title_and_the_assignee_can_change(self):
        original = a_task()

        edited = original.edit({"title": "  Nuevo título (sample) ", "assignee_id": "member-2"})

        assert edited.title == "Nuevo título (sample)"
        assert edited.assignee_id == "member-2"
        assert edited.version == original.version + 1

    def test_the_assignee_can_be_cleared_with_none(self):
        assert a_task().edit({"assignee_id": None}).assignee_id is None

    def test_no_changes_is_invalid(self):
        with pytest.raises(InvalidField) as raised:
            a_task().edit({})

        assert raised.value.field == "fields"

    @pytest.mark.parametrize("field", ["status", "phase", "project_id", "unknown"])
    def test_unknown_or_read_only_fields_are_rejected(self, field):
        with pytest.raises(InvalidField) as raised:
            a_task().edit({field: "x"})

        assert raised.value.field == field

    @pytest.mark.parametrize("status", [TaskStatus.DONE, TaskStatus.DISCARDED])
    def test_done_and_discarded_tasks_are_locked(self, status):
        with pytest.raises(TaskLocked):
            a_task(status=status).edit({"title": "Otro (sample)"})


class TestTransitions:
    def test_start_moves_a_todo_task_to_in_progress(self):
        moved = a_task().start()

        assert (moved.status, moved.version) == (TaskStatus.IN_PROGRESS, 2)

    @pytest.mark.parametrize(
        "status", [TaskStatus.IN_PROGRESS, TaskStatus.DONE, TaskStatus.DISCARDED]
    )
    def test_start_is_only_from_todo(self, status):
        with pytest.raises(InvalidTransition):
            a_task(status=status).start()

    def test_finish_records_the_completion_day(self):
        finished = a_task(TaskStatus.IN_PROGRESS).finish(TODAY)

        assert (finished.status, finished.completed_on, finished.version) == (
            TaskStatus.DONE,
            TODAY,
            2,
        )

    @pytest.mark.parametrize("status", [TaskStatus.TODO, TaskStatus.DONE, TaskStatus.DISCARDED])
    def test_finish_needs_in_progress(self, status):
        with pytest.raises(InvalidTransition):
            a_task(status=status).finish(TODAY)

    def test_return_goes_back_to_todo(self):
        returned = a_task(TaskStatus.IN_PROGRESS).return_to_todo()

        assert (returned.status, returned.version) == (TaskStatus.TODO, 2)

    @pytest.mark.parametrize("status", [TaskStatus.TODO, TaskStatus.DONE, TaskStatus.DISCARDED])
    def test_return_needs_in_progress(self, status):
        with pytest.raises(InvalidTransition):
            a_task(status=status).return_to_todo()

    def test_reopen_is_allowed_in_the_same_week_it_was_finished(self):
        done = a_task(TaskStatus.DONE, completed_on=date(2026, 12, 14), version=3)  # Monday

        reopened = done.reopen(date(2026, 12, 20))  # Sunday of that week

        assert (reopened.status, reopened.completed_on, reopened.version) == (
            TaskStatus.IN_PROGRESS,
            None,
            4,
        )

    def test_reopen_is_refused_from_the_next_week(self):
        done = a_task(TaskStatus.DONE, completed_on=date(2026, 12, 14))

        with pytest.raises(InvalidTransition):
            done.reopen(date(2026, 12, 21))

    @pytest.mark.parametrize(
        "status", [TaskStatus.TODO, TaskStatus.IN_PROGRESS, TaskStatus.DISCARDED]
    )
    def test_reopen_needs_done(self, status):
        with pytest.raises(InvalidTransition):
            a_task(status=status).reopen(TODAY)

    @pytest.mark.parametrize("status", [TaskStatus.TODO, TaskStatus.IN_PROGRESS])
    def test_discard_requires_a_reason(self, status):
        with pytest.raises(InvalidField) as raised:
            a_task(status=status).discard("  ")

        assert raised.value.field == "reason"

    def test_discard_keeps_the_reason(self):
        discarded = a_task(TaskStatus.IN_PROGRESS).discard(f"  {REASON} ")

        assert (discarded.status, discarded.discard_reason, discarded.version) == (
            TaskStatus.DISCARDED,
            REASON,
            2,
        )

    def test_the_discard_reason_has_a_limit(self):
        with pytest.raises(InvalidField):
            a_task().discard("x" * (REASON_LIMIT + 1))

    @pytest.mark.parametrize("status", [TaskStatus.DONE, TaskStatus.DISCARDED])
    def test_done_and_discarded_tasks_cannot_be_discarded(self, status):
        with pytest.raises(InvalidTransition):
            a_task(status=status).discard(REASON)

    def test_allowed_transitions_depend_on_the_status_and_the_week(self):
        monday = date(2026, 12, 14)
        sunday = date(2026, 12, 20)
        next_monday = date(2026, 12, 21)

        assert allowed_transitions(a_task()) == frozenset(
            {TaskTransition.START, TaskTransition.DISCARD}
        )
        assert allowed_transitions(a_task(TaskStatus.IN_PROGRESS)) == frozenset(
            {TaskTransition.FINISH, TaskTransition.RETURN, TaskTransition.DISCARD}
        )
        done = a_task(TaskStatus.DONE, completed_on=monday)
        assert allowed_transitions(done, sunday) == frozenset({TaskTransition.REOPEN})
        assert allowed_transitions(done, next_monday) == frozenset()
        assert allowed_transitions(a_task(TaskStatus.DISCARDED)) == frozenset()


class TestPermissions:
    def test_an_editor_of_the_current_phase_can_edit_a_todo_task(self):
        permissions = permissions_for(a_task(), can_edit_project=True, current_phase=4, today=TODAY)

        assert (permissions.can_edit, permissions.actions) == (True, ("start", "discard"))

    def test_an_in_progress_task_offers_finish_return_and_discard(self):
        permissions = permissions_for(
            a_task(TaskStatus.IN_PROGRESS), can_edit_project=True, current_phase=4, today=TODAY
        )

        assert permissions.actions == ("finish", "return", "discard")

    def test_a_done_task_can_only_be_reopened_in_the_same_week(self):
        same_week = a_task(TaskStatus.DONE, completed_on=date(2026, 12, 15))
        previous = a_task(TaskStatus.DONE, completed_on=date(2026, 12, 8))

        assert permissions_for(
            same_week, can_edit_project=True, current_phase=4, today=TODAY
        ).actions == ("reopen",)
        assert (
            permissions_for(previous, can_edit_project=True, current_phase=4, today=TODAY).actions
            == ()
        )
        assert (
            permissions_for(same_week, can_edit_project=True, current_phase=4, today=TODAY).can_edit
            is False
        )

    @pytest.mark.parametrize("status", [TaskStatus.DONE, TaskStatus.DISCARDED])
    def test_done_and_discarded_tasks_are_not_editable(self, status):
        permissions = permissions_for(
            a_task(status, completed_on=TODAY), can_edit_project=True, current_phase=4, today=TODAY
        )

        assert permissions.can_edit is False

    def test_previous_phases_are_read_only(self):
        permissions = permissions_for(a_task(), can_edit_project=True, current_phase=5, today=TODAY)

        assert (permissions.can_edit, permissions.actions) == (False, ())

    def test_without_edition_permission_nothing_is_offered(self):
        permissions = permissions_for(
            a_task(), can_edit_project=False, current_phase=4, today=TODAY
        )

        assert (permissions.can_edit, permissions.actions) == (False, ())

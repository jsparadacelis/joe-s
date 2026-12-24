"""Read a project's task board for a phase (RGB-40). Read-only: any member of the study.

The permissions of the board and of each task are computed here, server-side. Previous
phases are shown read-only; future phases have no tasks. `over_limit` is only a warning.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.shared.clock import studio_today
from backend.app.study.domain.context import RequestContext
from backend.app.tasks.application.authority import edition, wip_edition
from backend.app.tasks.application.clock import current_moment, utc_now
from backend.app.tasks.application.view import (
    BoardPermissions,
    BoardView,
    CommitmentView,
    TaskView,
    commitment_view,
    task_view,
)
from backend.app.tasks.domain.commitment import (
    can_record_cause,
    week_end,
    week_start_of,
)
from backend.app.tasks.domain.errors import InvalidField, ProjectNotFound
from backend.app.tasks.domain.ports import TaskRepository
from backend.app.tasks.domain.task import Task, TaskStatus


class ListTasks:
    def __init__(
        self,
        repository: TaskRepository,
        roles: ProjectRoleReader,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._repository = repository
        self._roles = roles
        self._clock = clock

    def read(self, context: RequestContext, code: str, phase: Any = None) -> BoardView:
        project = self._repository.get_project(code)
        if project is None:
            raise ProjectNotFound(code)
        if phase is not None and (
            isinstance(phase, bool) or not isinstance(phase, int) or not 0 <= phase <= 7
        ):
            raise InvalidField("phase", "debe ser un número entero entre 0 y 7")
        target_phase = project.current_phase if phase is None else phase
        now = current_moment(self._clock)
        today = studio_today(now)
        current_week = week_start_of(today)
        current_end = week_end(current_week)

        roles = self._roles.roles_of(project.id, context.user_id)
        editor = edition(context, project, roles).allowed
        wip_editor = wip_edition(context, project, roles).allowed

        tasks = self._repository.list_tasks(project.id)
        tasks_by_id = {task.id: task for task in tasks}
        visible = (
            []
            if target_phase > project.current_phase
            else [task for task in tasks if task.phase == target_phase]
        )

        commitments = self._repository.list_commitments(project.id)
        active = [commitment for commitment in commitments if commitment.active]
        commitment_weeks = (current_week, current_week + timedelta(days=7))
        per_task: dict[str, list[CommitmentView]] = {}
        for commitment in active:
            if commitment.week_start not in commitment_weeks:
                continue
            task = tasks_by_id.get(commitment.task_id)
            if task is None:
                continue
            per_task.setdefault(task.id, []).append(
                commitment_view(
                    commitment,
                    task,
                    can_edit_project=editor,
                    today=today,
                )
            )
        for items in per_task.values():
            items.sort(key=lambda item: (item.commitment.week_start, item.commitment.id))

        def view(task: Task) -> TaskView:
            return task_view(
                task,
                can_edit_project=editor,
                current_phase=project.current_phase,
                today=today,
                commitments=tuple(per_task.get(task.id, ())),
            )

        todo = [view(task) for task in visible if task.status is TaskStatus.TODO]
        in_progress = [view(task) for task in visible if task.status is TaskStatus.IN_PROGRESS]
        done_this_week = [
            view(task)
            for task in visible
            if task.status is TaskStatus.DONE
            and task.completed_on is not None
            and current_week <= task.completed_on <= current_end
        ]

        visible_ids = {task.id for task in visible}
        week_commitments = [
            commitment
            for commitment in active
            if commitment.week_start == current_week and commitment.task_id in visible_ids
        ]
        fulfilled = sum(
            1
            for commitment in week_commitments
            if commitment.fulfilled_by(tasks_by_id[commitment.task_id])
        )

        pending: list[CommitmentView] = []
        for commitment in active:
            if commitment.miss_cause is not None:
                continue
            if not can_record_cause(commitment.week_start, today):
                continue
            task = tasks_by_id.get(commitment.task_id)
            if task is None or commitment.fulfilled_by(task):
                continue
            pending.append(
                commitment_view(
                    commitment,
                    task,
                    can_edit_project=editor,
                    today=today,
                )
            )
        pending.sort(
            key=lambda item: (
                item.commitment.week_start,
                item.commitment.task_id,
                item.commitment.id,
            )
        )

        current_in_progress = sum(
            1
            for task in tasks
            if task.phase == project.current_phase and task.status is TaskStatus.IN_PROGRESS
        )
        board_editable = editor and target_phase == project.current_phase
        return BoardView(
            phase=target_phase,
            current_phase=project.current_phase,
            week_start=current_week,
            wip_limit=project.wip_limit,
            over_limit=(
                target_phase == project.current_phase and current_in_progress > project.wip_limit
            ),
            todo=todo,
            in_progress=in_progress,
            done_this_week=done_this_week,
            commitment_total=len(week_commitments),
            commitment_fulfilled=fulfilled,
            pending_causes=pending,
            permissions=BoardPermissions(can_edit=board_editable, can_edit_wip_limit=wip_editor),
        )

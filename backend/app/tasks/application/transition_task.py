"""Move a task through its states (RGB-40): start, finish, return, reopen, discard.

Only the team that edits the project acts, and only on tasks of its current phase. Every
change and every rejection is audited.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.audit.application.action_label import safe_action
from backend.app.audit.application.record import audit
from backend.app.audit.domain.ports import AuditLog
from backend.app.shared.clock import studio_today
from backend.app.study.domain.context import RequestContext
from backend.app.tasks.application.authority import edition
from backend.app.tasks.application.clock import current_moment, utc_now
from backend.app.tasks.application.trail import TASK_ENTITY, audit_rejection
from backend.app.tasks.application.view import TaskResult, task_view
from backend.app.tasks.domain.errors import (
    Forbidden,
    InvalidTransition,
    ProjectNotFound,
    TaskError,
    TaskNotFound,
    TaskReadOnly,
)
from backend.app.tasks.domain.ports import TaskRepository
from backend.app.tasks.domain.task import (
    Task,
    TaskTransition,
    allowed_transitions,
)


class TransitionTask:
    def __init__(
        self,
        repository: TaskRepository,
        roles: ProjectRoleReader,
        audit_log: AuditLog,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._repository = repository
        self._roles = roles
        self._audit_log = audit_log
        self._clock = clock

    def execute(
        self,
        context: RequestContext,
        code: str,
        task_id: str,
        action: Any,
        reason: Any = None,
    ) -> TaskResult:
        project = self._repository.get_project(code, lock=True)
        if project is None:
            raise ProjectNotFound(code)
        task = self._repository.get_task(project.id, task_id, lock=True)
        if task is None:
            raise TaskNotFound(task_id)
        today = studio_today(current_moment(self._clock))
        label = safe_action(action, _ACTIONS)
        roles = self._roles.roles_of(project.id, context.user_id)
        decision = edition(context, project, roles)
        if not decision.allowed:
            return self._reject(context, task, label, Forbidden(list(decision.who)))
        transition = _transition(label)
        if transition is None or transition not in allowed_transitions(task, today):
            return self._reject(
                context,
                task,
                label,
                InvalidTransition(task.status, label),
            )
        if task.phase != project.current_phase:
            return self._reject(
                context,
                task,
                transition.value,
                TaskReadOnly(task.phase, project.current_phase),
            )
        try:
            updated = _apply(task, transition, reason, today)
        except TaskError as error:
            return self._reject(context, task, transition.value, error)
        self._repository.save_task(updated)
        extra: dict[str, Any] = {}
        if transition in (TaskTransition.FINISH, TaskTransition.REOPEN):
            extra["completed_on"] = (
                None if updated.completed_on is None else updated.completed_on.isoformat()
            )
        elif transition is TaskTransition.DISCARD:
            extra["reason"] = updated.discard_reason
        audit(
            self._audit_log,
            context,
            entity=TASK_ENTITY,
            entity_id=updated.id,
            action=transition.value,
            old_value={"status": task.status.value, "version": task.version},
            new_value={
                "status": updated.status.value,
                "version": updated.version,
                **extra,
            },
            version=updated.version,
        )
        return TaskResult(
            task_view(
                updated,
                can_edit_project=True,
                current_phase=project.current_phase,
                today=today,
            ),
            None,
        )

    def _reject(
        self,
        context: RequestContext,
        task: Task,
        action: str,
        error: TaskError,
    ) -> TaskResult:
        audit_rejection(
            self._audit_log,
            context,
            entity=TASK_ENTITY,
            entity_id=task.id,
            action=action,
            error=error,
            old_value={"status": task.status.value, "version": task.version},
            version=task.version,
        )
        return TaskResult(None, error)


def _apply(task: Task, transition: TaskTransition, reason: Any, today: Any) -> Task:
    if transition is TaskTransition.START:
        return task.start()
    if transition is TaskTransition.FINISH:
        return task.finish(today)
    if transition is TaskTransition.RETURN:
        return task.return_to_todo()
    if transition is TaskTransition.REOPEN:
        return task.reopen(today)
    return task.discard(reason)


_ACTIONS = tuple(transition.value for transition in TaskTransition)


def _transition(action: str) -> TaskTransition | None:
    try:
        return TaskTransition(action)
    except ValueError:
        return None

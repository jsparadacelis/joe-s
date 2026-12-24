"""Edit the title or assignee of a task of the current phase (RGB-40)."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Any

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.audit.application.record import audit
from backend.app.audit.domain.ports import AuditLog
from backend.app.shared.clock import studio_today
from backend.app.study.domain.context import RequestContext
from backend.app.tasks.application.authority import edition
from backend.app.tasks.application.clock import current_moment, utc_now
from backend.app.tasks.application.create_task import NOT_A_MEMBER
from backend.app.tasks.application.trail import (
    TASK_ENTITY,
    audit_rejection,
    task_snapshot,
)
from backend.app.tasks.application.view import TaskResult, task_view
from backend.app.tasks.domain.errors import (
    Forbidden,
    InvalidField,
    ProjectNotFound,
    TaskError,
    TaskNotFound,
    TaskReadOnly,
)
from backend.app.tasks.domain.ports import TaskRepository
from backend.app.tasks.domain.task import Task


class EditTask:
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
        fields: Mapping[str, Any] | None,
    ) -> TaskResult:
        project = self._repository.get_project(code, lock=True)
        if project is None:
            raise ProjectNotFound(code)
        task = self._repository.get_task(project.id, task_id, lock=True)
        if task is None:
            raise TaskNotFound(task_id)
        roles = self._roles.roles_of(project.id, context.user_id)
        decision = edition(context, project, roles)
        if not decision.allowed:
            return self._reject(context, task, Forbidden(list(decision.who)), action="update")
        if task.phase != project.current_phase:
            return self._reject(
                context,
                task,
                TaskReadOnly(task.phase, project.current_phase),
                action="update",
            )
        try:
            edited = task.edit(fields if isinstance(fields, Mapping) else {})
            if (
                "assignee_id" in (fields or {})
                and edited.assignee_id is not None
                and not self._repository.is_member(edited.assignee_id)
            ):
                raise InvalidField("assignee_id", NOT_A_MEMBER)
        except TaskError as error:
            return self._reject(context, task, error, action="update")
        self._repository.save_task(edited)
        names = list(fields or {})
        before, after = task_snapshot(task), task_snapshot(edited)
        audit(
            self._audit_log,
            context,
            entity=TASK_ENTITY,
            entity_id=task.id,
            action="update",
            old_value={name: before[name] for name in names},
            new_value={name: after[name] for name in names},
            version=edited.version,
        )
        today = studio_today(current_moment(self._clock))
        return TaskResult(
            task_view(
                edited,
                can_edit_project=True,
                current_phase=project.current_phase,
                today=today,
            ),
            None,
        )

    def _reject(
        self, context: RequestContext, task: Task, error: TaskError, *, action: str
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

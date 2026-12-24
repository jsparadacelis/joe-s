"""Record a task in the project's current phase (RGB-40). Never changes the phase."""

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
)
from backend.app.tasks.domain.ports import TaskProject, TaskRepository
from backend.app.tasks.domain.task import Task

NOT_A_MEMBER = "debe ser un miembro no revocado del estudio"


class CreateTask:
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
        self, context: RequestContext, code: str, data: Mapping[str, Any] | None
    ) -> TaskResult:
        project = self._repository.get_project(code, lock=True)
        if project is None:
            raise ProjectNotFound(code)
        roles = self._roles.roles_of(project.id, context.user_id)
        decision = edition(context, project, roles)
        if not decision.allowed:
            return self._reject(context, project, Forbidden(list(decision.who)), action="create")
        try:
            if not isinstance(data, Mapping):
                raise InvalidField("fields", "debe ser un objeto con los datos de la tarea")
            task = Task.create(
                project_id=project.id,
                phase=project.current_phase,
                title=data.get("title"),
                assignee_id=data.get("assignee_id"),
                created_by=context.user_id,
            )
            if task.assignee_id is not None and not self._repository.is_member(task.assignee_id):
                raise InvalidField("assignee_id", NOT_A_MEMBER)
        except TaskError as error:
            return self._reject(context, project, error, action="create")
        saved = self._repository.add_task(project.id, task)
        audit(
            self._audit_log,
            context,
            entity=TASK_ENTITY,
            entity_id=saved.id,
            action="create",
            new_value=task_snapshot(saved),
            version=saved.version,
        )
        today = studio_today(current_moment(self._clock))
        return TaskResult(
            task_view(
                saved,
                can_edit_project=True,
                current_phase=project.current_phase,
                today=today,
            ),
            None,
        )

    def _reject(
        self,
        context: RequestContext,
        project: TaskProject,
        error: TaskError,
        *,
        action: str,
    ) -> TaskResult:
        audit_rejection(
            self._audit_log,
            context,
            entity=TASK_ENTITY,
            entity_id=project.code,
            action=action,
            error=error,
        )
        return TaskResult(None, error)

"""Change the project's WIP limit (RGB-40): same authority as pausing the project."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.audit.application.record import audit
from backend.app.audit.domain.ports import AuditLog
from backend.app.study.domain.context import RequestContext
from backend.app.tasks.application.authority import wip_edition
from backend.app.tasks.application.trail import (
    PROJECT_ENTITY,
    audit_rejection,
)
from backend.app.tasks.application.view import WipLimitResult
from backend.app.tasks.domain.errors import (
    Forbidden,
    InvalidField,
    ProjectNotFound,
    TaskError,
)
from backend.app.tasks.domain.ports import TaskProject, TaskRepository
from backend.app.tasks.domain.task import WIP_MAX, WIP_MIN


class EditWipLimit:
    def __init__(
        self,
        repository: TaskRepository,
        roles: ProjectRoleReader,
        audit_log: AuditLog,
    ) -> None:
        self._repository = repository
        self._roles = roles
        self._audit_log = audit_log

    def execute(
        self, context: RequestContext, code: str, data: Mapping[str, Any] | None
    ) -> WipLimitResult:
        project = self._repository.get_project(code, lock=True)
        if project is None:
            raise ProjectNotFound(code)
        roles = self._roles.roles_of(project.id, context.user_id)
        decision = wip_edition(context, project, roles)
        if not decision.allowed:
            return self._reject(context, project, Forbidden(list(decision.who)))
        try:
            if not isinstance(data, Mapping):
                raise InvalidField("fields", "debe ser un objeto con el límite WIP")
            limit = data.get("limit")
            if (
                isinstance(limit, bool)
                or not isinstance(limit, int)
                or not WIP_MIN <= limit <= WIP_MAX
            ):
                raise InvalidField(
                    "limit",
                    f"debe ser un número entero entre {WIP_MIN} y {WIP_MAX}",
                )
        except TaskError as error:
            return self._reject(context, project, error)
        self._repository.set_wip_limit(project.id, limit)
        audit(
            self._audit_log,
            context,
            entity=PROJECT_ENTITY,
            entity_id=project.id,
            action="edit_wip_limit",
            old_value={"wip_limit": project.wip_limit},
            new_value={"wip_limit": limit},
        )
        return WipLimitResult(limit, None)

    def _reject(
        self, context: RequestContext, project: TaskProject, error: TaskError
    ) -> WipLimitResult:
        audit_rejection(
            self._audit_log,
            context,
            entity=PROJECT_ENTITY,
            entity_id=project.id,
            action="edit_wip_limit",
            error=error,
            old_value={"wip_limit": project.wip_limit},
        )
        return WipLimitResult(None, error)

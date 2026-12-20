"""Mark a requirement task done or undone (RGB-37)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.audit.application.record import audit
from backend.app.audit.domain.ports import AuditLog
from backend.app.municipal.application.authority import MUNICIPAL_PHASE, edition
from backend.app.municipal.application.fields import data_mapping
from backend.app.municipal.application.trail import ENTITY, audit_rejection
from backend.app.municipal.application.view import MunicipalResult, view_for
from backend.app.municipal.domain.errors import (
    Forbidden,
    MunicipalError,
    NotInPhaseFour,
    ProcedureNotFound,
    ProjectNotFound,
    RequirementNotFound,
    TaskNotFound,
)
from backend.app.municipal.domain.ports import MunicipalRepository
from backend.app.municipal.domain.procedure import MunicipalProcedure
from backend.app.study.domain.context import RequestContext

ACTION = "update_task"


class ToggleRequirementTask:
    def __init__(
        self,
        repository: MunicipalRepository,
        roles: ProjectRoleReader,
        audit_log: AuditLog,
    ) -> None:
        self._repository = repository
        self._roles = roles
        self._audit_log = audit_log

    def execute(
        self,
        context: RequestContext,
        code: str,
        requirement_id: str,
        task_id: str,
        data: Mapping[str, Any] | None,
    ) -> MunicipalResult:
        project = self._repository.get_project(code, lock=True)
        if project is None:
            raise ProjectNotFound(code)
        procedure = self._repository.get(project.id, lock=True)
        if procedure is None:
            raise ProcedureNotFound()
        roles = self._roles.roles_of(project.id, context.user_id)
        decision = edition(context, project, roles)
        if not decision.allowed:
            return self._reject(
                context, procedure, requirement_id, task_id, Forbidden(list(decision.who))
            )
        if project.current_phase != MUNICIPAL_PHASE:
            return self._reject(context, procedure, requirement_id, task_id, NotInPhaseFour())
        old_done = next(
            (
                task.done
                for requirement in procedure.requirements
                if requirement.id == requirement_id
                for task in requirement.tasks
                if task.id == task_id
            ),
            None,
        )
        try:
            payload = data_mapping(data, "debe ser un objeto con los datos de la tarea")
            updated, task = procedure.toggle_task(requirement_id, task_id, payload.get("done"))
        except (RequirementNotFound, TaskNotFound):
            raise
        except MunicipalError as error:
            return self._reject(context, procedure, requirement_id, task_id, error)
        updated_requirement = next(
            requirement for requirement in updated.requirements if requirement.id == requirement_id
        )
        self._repository.save_requirement(updated_requirement)
        self._repository.save_task(requirement_id, task)
        self._repository.save(updated)
        audit(
            self._audit_log,
            context,
            entity=ENTITY,
            entity_id=updated.id,
            action=ACTION,
            old_value={
                "requirement_id": requirement_id,
                "task_id": task_id,
                "done": old_done,
                "version": procedure.version,
            },
            new_value={
                "requirement_id": requirement_id,
                "task_id": task_id,
                "done": task.done,
                "version": updated.version,
            },
            version=updated.version,
        )
        return MunicipalResult(view_for(updated, can_edit_project=True), None)

    def _reject(
        self,
        context: RequestContext,
        procedure: MunicipalProcedure,
        requirement_id: str,
        task_id: str,
        error: MunicipalError,
    ) -> MunicipalResult:
        audit_rejection(
            self._audit_log,
            context,
            entity_id=procedure.id,
            action=ACTION,
            error=error,
            old_value={
                "requirement_id": requirement_id,
                "task_id": task_id,
                "version": procedure.version,
            },
            version=procedure.version,
        )
        return MunicipalResult(None, error)

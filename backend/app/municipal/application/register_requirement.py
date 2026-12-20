"""Register a municipal requirement with its deadline, tasks and correction deliverable (RGB-37).

A requirement is registered from `presented` or `corrected`. It links the issued deliverable and
opens version n+1 as its correction (the issued copy stays immutable); the authority wait pause
is closed. Every change and rejection is audited.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Any

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.audit.application.record import audit
from backend.app.audit.domain.ports import AuditLog
from backend.app.deliverables.domain.status import Transition as DocumentTransition
from backend.app.municipal.application.authority import MUNICIPAL_PHASE, edition
from backend.app.municipal.application.fields import (
    _utc_now,
    close_authority_pause,
    pause_snapshot,
    requirement_input,
    studio_day,
)
from backend.app.municipal.application.trail import (
    DELIVERABLE_ENTITY,
    ENTITY,
    audit_rejection,
    requirement_snapshot,
)
from backend.app.municipal.application.view import MunicipalResult, view_for
from backend.app.municipal.domain.errors import (
    Forbidden,
    InvalidTransition,
    IssuedDeliverableMissing,
    MunicipalError,
    NotInPhaseFour,
    ProcedureNotFound,
    ProjectNotFound,
)
from backend.app.municipal.domain.ports import MunicipalRepository
from backend.app.municipal.domain.procedure import MunicipalProcedure, allowed_actions
from backend.app.study.domain.context import RequestContext
from backend.app.timing.domain.ports import PauseRepository

ACTION = "require"


class RegisterRequirement:
    def __init__(
        self,
        repository: MunicipalRepository,
        pauses: PauseRepository,
        roles: ProjectRoleReader,
        audit_log: AuditLog,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._repository = repository
        self._pauses = pauses
        self._roles = roles
        self._audit_log = audit_log
        self._clock = clock

    def execute(
        self, context: RequestContext, code: str, data: Mapping[str, Any] | None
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
            return self._reject(context, procedure, Forbidden(list(decision.who)))
        if project.current_phase != MUNICIPAL_PHASE:
            return self._reject(context, procedure, NotInPhaseFour())
        if ACTION not in allowed_actions(procedure.status):
            return self._reject(context, procedure, InvalidTransition(procedure.status, ACTION))
        now = self._clock()
        today = studio_day(self._clock)
        try:
            fields, deliverable_id = requirement_input(data)
            issued = self._repository.get_issued_deliverable(project.id, deliverable_id)
            if issued is None:
                raise IssuedDeliverableMissing(deliverable_id)
            updated, requirement = procedure.register_requirement(
                description=fields.description,
                received_on=fields.received_on,
                due_on=fields.due_on,
                tasks=fields.tasks,
                issued_deliverable_id=issued.id,
                issued_version=issued.version,
                correction_deliverable_id=issued.id,
                correction_version=issued.version + 1,
                now=today,
            )
            correction_version = self._repository.open_correction(
                project.id, issued.id, context.user_id, now
            )
            if correction_version != issued.version + 1:
                raise RuntimeError("the correction version does not follow the issued one")
        except MunicipalError as error:
            return self._reject(context, procedure, error)
        saved_requirement = self._repository.add_requirement(procedure.id, requirement)
        updated = updated.with_requirement(saved_requirement)
        self._repository.save(updated)
        closed = close_authority_pause(self._pauses, project.id, context=context, today=today)
        new_value: dict[str, Any] = {
            "status": updated.status.value,
            "version": updated.version,
            "requirement": requirement_snapshot(saved_requirement),
        }
        if closed is not None:
            new_value["closed_pause"] = pause_snapshot(closed)
        audit(
            self._audit_log,
            context,
            entity=ENTITY,
            entity_id=updated.id,
            action=ACTION,
            old_value={"status": procedure.status.value, "version": procedure.version},
            new_value=new_value,
            version=updated.version,
        )
        audit(
            self._audit_log,
            context,
            entity=DELIVERABLE_ENTITY,
            entity_id=issued.id,
            action=DocumentTransition.CORRECT.value,
            old_value={"status": "issued", "version": issued.version},
            new_value={
                "status": "corrected",
                "version": correction_version,
                "requirement_id": saved_requirement.id,
            },
            version=correction_version,
        )
        return MunicipalResult(view_for(updated, can_edit_project=True), None)

    def _reject(
        self,
        context: RequestContext,
        procedure: MunicipalProcedure,
        error: MunicipalError,
    ) -> MunicipalResult:
        audit_rejection(
            self._audit_log,
            context,
            entity_id=procedure.id,
            action=ACTION,
            error=error,
            old_value={"status": procedure.status.value, "version": procedure.version},
            version=procedure.version,
        )
        return MunicipalResult(None, error)

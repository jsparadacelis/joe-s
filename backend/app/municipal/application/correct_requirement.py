"""Present the correction of a municipal requirement and wait for the authority again (RGB-37).

Only when every task of the open requirement is done. The requirement is marked corrected and
an `authority_wait` pause opens with the promised response date. Every rejection is audited.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Any

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.audit.application.record import audit
from backend.app.audit.domain.ports import AuditLog
from backend.app.municipal.application.authority import MUNICIPAL_PHASE, edition
from backend.app.municipal.application.fields import (
    _utc_now,
    expected_resumption,
    open_authority_pause,
    pause_snapshot,
    studio_day,
)
from backend.app.municipal.application.trail import ENTITY, audit_rejection
from backend.app.municipal.application.view import MunicipalResult, view_for
from backend.app.municipal.domain.errors import (
    Forbidden,
    MunicipalError,
    NotInPhaseFour,
    ProcedureNotFound,
    ProjectNotFound,
    ProjectPaused,
    RequirementNotFound,
)
from backend.app.municipal.domain.ports import MunicipalRepository
from backend.app.municipal.domain.procedure import MunicipalProcedure
from backend.app.study.domain.context import RequestContext
from backend.app.timing.domain.ports import PauseRepository

ACTION = "correct"


class CorrectRequirement:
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
        self,
        context: RequestContext,
        code: str,
        requirement_id: str,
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
            return self._reject(context, procedure, requirement_id, Forbidden(list(decision.who)))
        if project.current_phase != MUNICIPAL_PHASE:
            return self._reject(context, procedure, requirement_id, NotInPhaseFour())
        today = studio_day(self._clock)
        try:
            corrected = procedure.correct(requirement_id, today)
        except RequirementNotFound:
            raise
        except MunicipalError as error:
            return self._reject(context, procedure, requirement_id, error)
        try:
            expected = expected_resumption(data, today)
        except MunicipalError as error:
            return self._reject(context, procedure, requirement_id, error)
        if self._pauses.get_open_pause(project.id) is not None:
            return self._reject(context, procedure, requirement_id, ProjectPaused())
        corrected_requirement = next(
            requirement
            for requirement in corrected.requirements
            if requirement.id == requirement_id
        )
        self._repository.save_requirement(corrected_requirement)
        self._repository.save(corrected)
        pause = open_authority_pause(
            self._pauses, project, expected=expected, context=context, today=today
        )
        audit(
            self._audit_log,
            context,
            entity=ENTITY,
            entity_id=corrected.id,
            action=ACTION,
            old_value={
                "status": procedure.status.value,
                "version": procedure.version,
                "requirement_id": requirement_id,
            },
            new_value={
                "status": corrected.status.value,
                "version": corrected.version,
                "requirement_id": requirement_id,
                "completed_on": today.isoformat(),
                "pause": pause_snapshot(pause),
            },
            version=corrected.version,
        )
        return MunicipalResult(
            view_for(corrected, can_edit_project=True, expected_answer=expected), None
        )

    def _reject(
        self,
        context: RequestContext,
        procedure: MunicipalProcedure,
        requirement_id: str,
        error: MunicipalError,
    ) -> MunicipalResult:
        audit_rejection(
            self._audit_log,
            context,
            entity_id=procedure.id,
            action=ACTION,
            error=error,
            old_value={
                "status": procedure.status.value,
                "version": procedure.version,
                "requirement_id": requirement_id,
            },
            version=procedure.version,
        )
        return MunicipalResult(None, error)

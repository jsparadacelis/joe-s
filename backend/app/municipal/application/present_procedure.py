"""Present the project's municipal procedure and open the authority wait (RGB-37).

Only the team that edits the project, in phase 4, may present it once. Presenting opens an
`authority_wait` pause with the promised response date. Every rejection is audited.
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
    AlreadyPresented,
    Forbidden,
    MunicipalError,
    NotInPhaseFour,
    ProjectNotFound,
    ProjectPaused,
)
from backend.app.municipal.domain.ports import MunicipalProject, MunicipalRepository
from backend.app.municipal.domain.procedure import MunicipalProcedure
from backend.app.study.domain.context import RequestContext
from backend.app.timing.domain.ports import PauseRepository


class PresentProcedure:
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
        roles = self._roles.roles_of(project.id, context.user_id)
        decision = edition(context, project, roles)
        if not decision.allowed:
            return self._reject(context, project, None, Forbidden(list(decision.who)))
        if project.current_phase != MUNICIPAL_PHASE:
            return self._reject(context, project, None, NotInPhaseFour())
        existing = self._repository.get(project.id, lock=True)
        if existing is not None:
            return self._reject(context, project, existing, AlreadyPresented())
        today = studio_day(self._clock)
        try:
            expected = expected_resumption(data, today)
        except MunicipalError as error:
            return self._reject(context, project, None, error)
        if self._pauses.get_open_pause(project.id) is not None:
            return self._reject(context, project, None, ProjectPaused())
        procedure = MunicipalProcedure.present(project_id=project.id, presented_on=today)
        saved = self._repository.add(project.id, procedure)
        pause = open_authority_pause(
            self._pauses, project, expected=expected, context=context, today=today
        )
        audit(
            self._audit_log,
            context,
            entity=ENTITY,
            entity_id=saved.id,
            action="present",
            new_value={
                "status": saved.status.value,
                "presented_on": today.isoformat(),
                "version": saved.version,
                "pause": pause_snapshot(pause),
            },
            version=saved.version,
        )
        return MunicipalResult(
            view_for(saved, can_edit_project=True, expected_answer=expected), None
        )

    def _reject(
        self,
        context: RequestContext,
        project: MunicipalProject,
        existing: MunicipalProcedure | None,
        error: MunicipalError,
    ) -> MunicipalResult:
        audit_rejection(
            self._audit_log,
            context,
            entity_id=existing.id if existing is not None else project.code,
            action="present",
            error=error,
            old_value=None
            if existing is None
            else {"status": existing.status.value, "version": existing.version},
            version=None if existing is None else existing.version,
        )
        return MunicipalResult(None, error)

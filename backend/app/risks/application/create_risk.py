"""Record a risk or an issue of a project (RGB-39). Never changes the phase.

Only the team that edits the project records them, and the owner must be a member of the
study. Every creation and every rejection is audited with who, what, when and version.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.audit.application.record import audit
from backend.app.audit.domain.ports import AuditLog
from backend.app.risks.application.authority import edition
from backend.app.risks.application.trail import RISK_ENTITY, audit_rejection, risk_snapshot
from backend.app.risks.application.view import RiskResult, risk_view
from backend.app.risks.domain.errors import Forbidden, InvalidField, ProjectNotFound, RiskError
from backend.app.risks.domain.ports import RiskProject, RiskRepository
from backend.app.risks.domain.risk import Risk
from backend.app.study.domain.context import RequestContext

NOT_A_MEMBER = "debe ser un miembro del estudio"


class CreateRisk:
    def __init__(
        self, repository: RiskRepository, roles: ProjectRoleReader, audit_log: AuditLog
    ) -> None:
        self._repository = repository
        self._roles = roles
        self._audit_log = audit_log

    def execute(
        self, context: RequestContext, code: str, data: Mapping[str, Any] | None
    ) -> RiskResult:
        """Business rejections are returned (and audited); only an unknown project is raised."""
        project = self._repository.get_project(code, lock=True)
        if project is None:
            raise ProjectNotFound(code)
        roles = self._roles.roles_of(project.id, context.user_id)
        decision = edition(context, project, roles)
        if not decision.allowed:
            return self._reject(context, project, Forbidden(list(decision.who)))
        try:
            if not isinstance(data, Mapping):
                raise InvalidField("fields", "debe ser un objeto con los datos del riesgo")
            risk = Risk.create(
                project_id=project.id,
                kind=data.get("kind"),
                description=data.get("description"),
                impact=data.get("impact"),
                owner_id=data.get("owner_id"),
                response=data.get("response"),
                review_on=data.get("review_on"),
            )
            if not self._repository.is_member(risk.owner_id or ""):
                raise InvalidField("owner_id", NOT_A_MEMBER)
        except RiskError as error:
            return self._reject(context, project, error)
        saved = self._repository.add(project.id, risk)
        audit(
            self._audit_log,
            context,
            entity=RISK_ENTITY,
            entity_id=saved.id,
            action="create",
            new_value=risk_snapshot(saved),
            version=saved.version,
        )
        return RiskResult(risk_view(saved, editor=True), None)

    def _reject(
        self, context: RequestContext, project: RiskProject, error: RiskError
    ) -> RiskResult:
        audit_rejection(
            self._audit_log,
            context,
            entity=RISK_ENTITY,
            entity_id=project.code,
            action="create",
            error=error,
        )
        return RiskResult(None, error)

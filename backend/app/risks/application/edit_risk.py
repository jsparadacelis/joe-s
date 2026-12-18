"""Edit a risk or an issue (RGB-39): description, impact, owner, response and review date.

Closed and dismissed items are locked; a new owner must be a member of the study. Every edit
and every rejection is audited.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.audit.application.record import audit
from backend.app.audit.domain.ports import AuditLog
from backend.app.risks.application.authority import edition
from backend.app.risks.application.create_risk import NOT_A_MEMBER
from backend.app.risks.application.trail import RISK_ENTITY, audit_rejection, risk_snapshot
from backend.app.risks.application.view import RiskResult, risk_view
from backend.app.risks.domain.errors import (
    Forbidden,
    InvalidField,
    ProjectNotFound,
    RiskError,
    RiskNotFound,
)
from backend.app.risks.domain.ports import RiskRepository
from backend.app.risks.domain.risk import Risk
from backend.app.study.domain.context import RequestContext


class EditRisk:
    def __init__(
        self, repository: RiskRepository, roles: ProjectRoleReader, audit_log: AuditLog
    ) -> None:
        self._repository = repository
        self._roles = roles
        self._audit_log = audit_log

    def execute(
        self,
        context: RequestContext,
        code: str,
        risk_id: str,
        fields: Mapping[str, Any] | None,
    ) -> RiskResult:
        project = self._repository.get_project(code, lock=True)
        if project is None:
            raise ProjectNotFound(code)
        risk = self._repository.get(project.id, risk_id, lock=True)
        if risk is None:
            raise RiskNotFound(risk_id)
        roles = self._roles.roles_of(project.id, context.user_id)
        decision = edition(context, project, roles)
        if not decision.allowed:
            return self._reject(context, risk, Forbidden(list(decision.who)))
        changes: Mapping[str, Any] = fields if isinstance(fields, Mapping) else {}
        try:
            edited = risk.edit(changes)
            if (
                "owner_id" in changes
                and edited.owner_id is not None
                and not self._repository.is_member(edited.owner_id)
            ):
                raise InvalidField("owner_id", NOT_A_MEMBER)
        except RiskError as error:
            return self._reject(context, risk, error)
        self._repository.save(edited)
        names = list(changes)
        before, after = risk_snapshot(risk), risk_snapshot(edited)
        audit(
            self._audit_log,
            context,
            entity=RISK_ENTITY,
            entity_id=edited.id,
            action="update",
            old_value={name: before[name] for name in names},
            new_value={name: after[name] for name in names},
            version=edited.version,
        )
        return RiskResult(risk_view(edited, editor=True), None)

    def _reject(self, context: RequestContext, risk: Risk, error: RiskError) -> RiskResult:
        audit_rejection(
            self._audit_log,
            context,
            entity=RISK_ENTITY,
            entity_id=risk.id,
            action="update",
            error=error,
            old_value={"status": risk.status.value, "version": risk.version},
            version=risk.version,
        )
        return RiskResult(None, error)

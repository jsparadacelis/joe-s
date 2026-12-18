"""Propose a risk from a cross-data alert of the project (RGB-39).

A person asks for it and the risk stays «proposed», without owner: only a person of the team
that edits the project accepts it (or dismisses it with a reason). Neither the system nor the
AI accepts anything. The alerts arrive through the `ActiveAlerts` port, recalculated now.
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
from backend.app.risks.domain.errors import (
    AlertAlreadyProposed,
    Forbidden,
    InvalidField,
    ProjectNotFound,
    RiskError,
    UnknownAlert,
)
from backend.app.risks.domain.ports import ActiveAlerts, RiskProject, RiskRepository
from backend.app.risks.domain.risk import Risk
from backend.app.study.domain.context import RequestContext

ACTION = "propose"


class ProposeRiskFromAlert:
    def __init__(
        self,
        repository: RiskRepository,
        alerts: ActiveAlerts,
        roles: ProjectRoleReader,
        audit_log: AuditLog,
    ) -> None:
        self._repository = repository
        self._alerts = alerts
        self._roles = roles
        self._audit_log = audit_log

    def execute(
        self, context: RequestContext, code: str, data: Mapping[str, Any] | None
    ) -> RiskResult:
        project = self._repository.get_project(code, lock=True)
        if project is None:
            raise ProjectNotFound(code)
        roles = self._roles.roles_of(project.id, context.user_id)
        decision = edition(context, project, roles)
        if not decision.allowed:
            return self._reject(context, project, Forbidden(list(decision.who)))
        try:
            alert_code = _alert_code(data)
            alert = next(
                (a for a in self._alerts.alerts_of(project.id) if a.code == alert_code), None
            )
            if alert is None:
                raise UnknownAlert(alert_code)
            if self._repository.has_pending_alert(project.id, alert_code):
                raise AlertAlreadyProposed(alert_code)
        except RiskError as error:
            return self._reject(context, project, error)
        saved = self._repository.add(project.id, Risk.propose_from_alert(project.id, alert))
        audit(
            self._audit_log,
            context,
            entity=RISK_ENTITY,
            entity_id=saved.id,
            action=ACTION,
            old_value={"alert_code": alert_code},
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
            action=ACTION,
            error=error,
        )
        return RiskResult(None, error)


def _alert_code(data: Mapping[str, Any] | None) -> str:
    value = data.get("alert_code") if isinstance(data, Mapping) else None
    if not isinstance(value, str) or not value.strip():
        raise InvalidField("alert_code", "es obligatorio")
    return value.strip()

"""Move a risk or an issue through its states (RGB-39): accept, dismiss, close, occur.

Only the team that edits the project acts. Accepting needs an owner, dismissing a reason;
occurring closes the risk and opens a linked issue with its data. Every change and every
rejection is audited (occurring leaves two events: `occur` on the risk, `create` on the issue).
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.audit.application.action_label import safe_action
from backend.app.audit.application.record import audit
from backend.app.audit.domain.ports import AuditLog
from backend.app.risks.application.authority import edition
from backend.app.risks.application.trail import RISK_ENTITY, audit_rejection, risk_snapshot
from backend.app.risks.application.view import RiskResult, risk_view
from backend.app.risks.domain.errors import (
    Forbidden,
    InvalidTransition,
    ProjectNotFound,
    RiskError,
    RiskNotFound,
)
from backend.app.risks.domain.ports import RiskRepository
from backend.app.risks.domain.risk import Risk, RiskTransition, allowed_transitions
from backend.app.study.domain.context import RequestContext


class TransitionRisk:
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
        action: Any,
        reason: Any = None,
    ) -> RiskResult:
        project = self._repository.get_project(code, lock=True)
        if project is None:
            raise ProjectNotFound(code)
        risk = self._repository.get(project.id, risk_id, lock=True)
        if risk is None:
            raise RiskNotFound(risk_id)
        label = safe_action(action, _ACTIONS)
        transition = _transition(label)
        if transition is None or transition not in allowed_transitions(risk):
            return self._reject(context, risk, label, InvalidTransition(risk.status, label))
        roles = self._roles.roles_of(project.id, context.user_id)
        decision = edition(context, project, roles)
        if not decision.allowed:
            return self._reject(context, risk, transition.value, Forbidden(list(decision.who)))
        try:
            updated, issue = _apply(risk, transition, reason)
        except RiskError as error:
            return self._reject(context, risk, transition.value, error)
        extra: dict[str, Any] = {}
        if issue is not None:
            issue = self._repository.add(project.id, issue)
            updated = replace(updated, issue_id=issue.id)
            extra["issue_id"] = issue.id
        elif transition is RiskTransition.DISMISS:
            extra["reason"] = updated.dismissal_reason
        self._repository.save(updated)
        audit(
            self._audit_log,
            context,
            entity=RISK_ENTITY,
            entity_id=updated.id,
            action=transition.value,
            old_value={"status": risk.status.value, "version": risk.version},
            new_value={"status": updated.status.value, "version": updated.version, **extra},
            version=updated.version,
        )
        if issue is not None:
            audit(
                self._audit_log,
                context,
                entity=RISK_ENTITY,
                entity_id=issue.id,
                action="create",
                new_value={**risk_snapshot(issue), "from_risk_id": issue.from_risk_id},
                version=issue.version,
            )
        return RiskResult(risk_view(updated, editor=True), None)

    def _reject(
        self, context: RequestContext, risk: Risk, action: str, error: RiskError
    ) -> RiskResult:
        audit_rejection(
            self._audit_log,
            context,
            entity=RISK_ENTITY,
            entity_id=risk.id,
            action=action,
            error=error,
            old_value={"status": risk.status.value, "version": risk.version},
            version=risk.version,
        )
        return RiskResult(None, error)


def _apply(risk: Risk, transition: RiskTransition, reason: Any) -> tuple[Risk, Risk | None]:
    if transition is RiskTransition.ACCEPT:
        return risk.accept(), None
    if transition is RiskTransition.DISMISS:
        return risk.dismiss(reason), None
    if transition is RiskTransition.CLOSE:
        return risk.close(), None
    return risk.occur()


_ACTIONS = tuple(transition.value for transition in RiskTransition)


def _transition(action: str) -> RiskTransition | None:
    try:
        return RiskTransition(action)
    except ValueError:
        return None

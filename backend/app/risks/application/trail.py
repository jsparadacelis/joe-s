"""The audit trail of the risk register: entities, snapshots and rejections (RGB-39)."""

from __future__ import annotations

from typing import Any

from backend.app.audit.application.record import audit
from backend.app.audit.domain.event import Outcome
from backend.app.audit.domain.ports import AuditLog
from backend.app.risks.domain.errors import RiskError
from backend.app.risks.domain.risk import Risk
from backend.app.study.domain.context import RequestContext

RISK_ENTITY = "risk"
DECISION_ENTITY = "decision"


def risk_snapshot(risk: Risk) -> dict[str, Any]:
    """What the audit trail keeps of a new risk or issue."""
    return {
        "kind": risk.kind.value,
        "status": risk.status.value,
        "description": risk.description,
        "impact": risk.impact.value,
        "owner_id": risk.owner_id,
        "response": risk.response,
        "review_on": None if risk.review_on is None else risk.review_on.isoformat(),
        "origin_alert": risk.origin_alert,
    }


def audit_rejection(
    audit_log: AuditLog,
    context: RequestContext,
    *,
    entity: str,
    entity_id: str,
    action: str,
    error: RiskError,
    old_value: dict[str, Any] | None = None,
    version: int | None = None,
) -> None:
    audit(
        audit_log,
        context,
        entity=entity,
        entity_id=entity_id,
        action=action,
        old_value=old_value,
        new_value={"error": error.code},
        version=version,
        outcome=Outcome.REJECTED,
    )

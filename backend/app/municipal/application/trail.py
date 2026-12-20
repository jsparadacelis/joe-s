"""Audit trail of the municipal procedure: entity, snapshots and rejections (RGB-37)."""

from __future__ import annotations

from typing import Any

from backend.app.audit.application.record import audit
from backend.app.audit.domain.event import Outcome
from backend.app.audit.domain.ports import AuditLog
from backend.app.municipal.domain.errors import MunicipalError
from backend.app.municipal.domain.procedure import Requirement
from backend.app.study.domain.context import RequestContext

ENTITY = "municipal_procedure"
DELIVERABLE_ENTITY = "deliverable"


def requirement_snapshot(requirement: Requirement) -> dict[str, Any]:
    return {
        "id": requirement.id,
        "description": requirement.description,
        "received_on": requirement.received_on.isoformat(),
        "due_on": requirement.due_on.isoformat(),
        "status": requirement.status.value,
        "issued_deliverable_id": requirement.issued_deliverable_id,
        "issued_version": requirement.issued_version,
        "correction_deliverable_id": requirement.correction_deliverable_id,
        "correction_version": requirement.correction_version,
        "tasks": [
            {"id": task.id, "description": task.description, "done": task.done}
            for task in requirement.tasks
        ],
    }


def audit_rejection(
    audit_log: AuditLog,
    context: RequestContext,
    *,
    entity_id: str,
    action: str,
    error: MunicipalError,
    old_value: dict[str, Any] | None = None,
    version: int | None = None,
) -> None:
    audit(
        audit_log,
        context,
        entity=ENTITY,
        entity_id=entity_id,
        action=action,
        old_value=old_value,
        new_value={"error": error.code},
        version=version,
        outcome=Outcome.REJECTED,
    )

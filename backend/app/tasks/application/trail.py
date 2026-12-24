"""The audit trail of the task board: entities, snapshots and rejections (RGB-40)."""

from __future__ import annotations

from typing import Any

from backend.app.audit.application.record import audit
from backend.app.audit.domain.event import Outcome
from backend.app.audit.domain.ports import AuditLog
from backend.app.study.domain.context import RequestContext
from backend.app.tasks.domain.commitment import Commitment
from backend.app.tasks.domain.errors import TaskError
from backend.app.tasks.domain.task import Task

TASK_ENTITY = "task"
COMMITMENT_ENTITY = "task_commitment"
PROJECT_ENTITY = "project"


def _iso(value: Any) -> str | None:
    return None if value is None else value.isoformat()


def task_snapshot(task: Task) -> dict[str, Any]:
    return {
        "title": task.title,
        "assignee_id": task.assignee_id,
        "phase": task.phase,
        "status": task.status.value,
        "discard_reason": task.discard_reason,
        "completed_on": _iso(task.completed_on),
    }


def commitment_snapshot(commitment: Commitment) -> dict[str, Any]:
    return {
        "task_id": commitment.task_id,
        "week_start": commitment.week_start.isoformat(),
        "committed_by": commitment.committed_by,
        "withdrawn_at": _iso(commitment.withdrawn_at),
        "miss_cause": commitment.miss_cause,
        "cause_recorded_by": commitment.cause_recorded_by,
    }


def audit_rejection(
    audit_log: AuditLog,
    context: RequestContext,
    *,
    entity: str,
    entity_id: str,
    action: str,
    error: TaskError,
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

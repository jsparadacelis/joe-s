"""Record the reason a weekly commitment was missed (RGB-40), from Friday of its week on.

It works in later weeks and even if the project changed phase or the task was discarded.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Any

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.audit.application.record import audit
from backend.app.audit.domain.ports import AuditLog
from backend.app.shared.clock import studio_today
from backend.app.study.domain.context import RequestContext
from backend.app.tasks.application.authority import edition
from backend.app.tasks.application.clock import current_moment, utc_now
from backend.app.tasks.application.trail import (
    COMMITMENT_ENTITY,
    audit_rejection,
    commitment_snapshot,
)
from backend.app.tasks.application.view import CommitmentResult, commitment_view
from backend.app.tasks.domain.commitment import parse_week_start
from backend.app.tasks.domain.errors import (
    CommitmentNotFound,
    Forbidden,
    ProjectNotFound,
    TaskError,
    TaskNotFound,
)
from backend.app.tasks.domain.ports import TaskRepository
from backend.app.tasks.domain.task import Task


class RecordMissCause:
    def __init__(
        self,
        repository: TaskRepository,
        roles: ProjectRoleReader,
        audit_log: AuditLog,
        clock: Callable[[], datetime] = utc_now,
    ) -> None:
        self._repository = repository
        self._roles = roles
        self._audit_log = audit_log
        self._clock = clock

    def execute(
        self,
        context: RequestContext,
        code: str,
        task_id: str,
        week_start: Any,
        data: Mapping[str, Any] | None,
    ) -> CommitmentResult:
        project = self._repository.get_project(code, lock=True)
        if project is None:
            raise ProjectNotFound(code)
        task = self._repository.get_task(project.id, task_id, lock=True)
        if task is None:
            raise TaskNotFound(task_id)
        roles = self._roles.roles_of(project.id, context.user_id)
        decision = edition(context, project, roles)
        if not decision.allowed:
            return self._reject(context, task, Forbidden(list(decision.who)), existing=None)
        try:
            week = parse_week_start("week_start", week_start)
        except TaskError as error:
            return self._reject(context, task, error, existing=None)
        existing = self._repository.get_commitment(project.id, task.id, week, lock=True)
        if existing is None:
            raise CommitmentNotFound(task.id, week.isoformat())
        now = current_moment(self._clock)
        today = studio_today(now)
        cause = data.get("cause") if isinstance(data, Mapping) else None
        try:
            recorded = existing.record_cause(
                cause, by=context.user_id, now=now, today=today, task=task
            )
        except TaskError as error:
            return self._reject(context, task, error, existing=existing)
        self._repository.save_commitment(recorded)
        audit(
            self._audit_log,
            context,
            entity=COMMITMENT_ENTITY,
            entity_id=recorded.id,
            action="miss_cause",
            old_value=commitment_snapshot(existing),
            new_value=commitment_snapshot(recorded),
            version=recorded.version,
        )
        return CommitmentResult(
            commitment_view(recorded, task, can_edit_project=True, today=today), None
        )

    def _reject(
        self,
        context: RequestContext,
        task: Task,
        error: TaskError,
        *,
        existing: Any,
    ) -> CommitmentResult:
        audit_rejection(
            self._audit_log,
            context,
            entity=COMMITMENT_ENTITY,
            entity_id=task.id,
            action="miss_cause",
            error=error,
            old_value=None if existing is None else commitment_snapshot(existing),
            version=None if existing is None else existing.version,
        )
        return CommitmentResult(None, error)

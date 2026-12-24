"""Commit a task for the current or next week (RGB-40): PUT is idempotent and reuses rows."""

from __future__ import annotations

from collections.abc import Callable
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
from backend.app.tasks.domain.commitment import (
    Commitment,
    allowed_commitment_week,
    parse_week_start,
)
from backend.app.tasks.domain.errors import (
    Forbidden,
    InvalidField,
    ProjectNotFound,
    TaskError,
    TaskNotCommittable,
    TaskNotFound,
    TaskReadOnly,
)
from backend.app.tasks.domain.ports import TaskRepository
from backend.app.tasks.domain.task import Task, TaskStatus


class CommitTask:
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
        self, context: RequestContext, code: str, task_id: str, week_start: Any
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
            return self._reject(
                context,
                task,
                Forbidden(list(decision.who)),
                existing=None,
            )
        now = current_moment(self._clock)
        today = studio_today(now)
        try:
            week = parse_week_start("week_start", week_start)
            if not allowed_commitment_week(today, week):
                raise InvalidField(
                    "week_start",
                    "solo puede comprometerse la semana actual o la siguiente",
                )
        except TaskError as error:
            return self._reject(context, task, error, existing=None)
        if task.phase != project.current_phase:
            return self._reject(
                context,
                task,
                TaskReadOnly(task.phase, project.current_phase),
                existing=None,
            )
        if task.status not in (TaskStatus.TODO, TaskStatus.IN_PROGRESS):
            return self._reject(context, task, TaskNotCommittable(task.status), existing=None)
        existing = self._repository.get_commitment(project.id, task.id, week, lock=True)
        if existing is None:
            committed = Commitment.commit(
                project_id=project.id,
                task_id=task.id,
                week_start=week,
                committed_by=context.user_id,
                now=now,
            )
            saved = self._repository.add_commitment(project.id, committed)
            audit(
                self._audit_log,
                context,
                entity=COMMITMENT_ENTITY,
                entity_id=saved.id,
                action="commit",
                new_value=commitment_snapshot(saved),
                version=saved.version,
            )
            return CommitmentResult(
                commitment_view(saved, task, can_edit_project=True, today=today), None
            )
        if existing.active:
            return CommitmentResult(
                commitment_view(existing, task, can_edit_project=True, today=today), None
            )
        recommitted = existing.recommit(context.user_id, now)
        self._repository.save_commitment(recommitted)
        audit(
            self._audit_log,
            context,
            entity=COMMITMENT_ENTITY,
            entity_id=recommitted.id,
            action="recommit",
            old_value=commitment_snapshot(existing),
            new_value=commitment_snapshot(recommitted),
            version=recommitted.version,
        )
        return CommitmentResult(
            commitment_view(recommitted, task, can_edit_project=True, today=today), None
        )

    def _reject(
        self,
        context: RequestContext,
        task: Task,
        error: TaskError,
        *,
        existing: Commitment | None,
    ) -> CommitmentResult:
        audit_rejection(
            self._audit_log,
            context,
            entity=COMMITMENT_ENTITY,
            entity_id=task.id,
            action="commit",
            error=error,
            old_value=None if existing is None else commitment_snapshot(existing),
            version=None if existing is None else existing.version,
        )
        return CommitmentResult(None, error)

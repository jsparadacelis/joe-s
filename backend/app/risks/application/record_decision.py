"""Record an approved decision of a project (RGB-39), possibly superseding an earlier one.

Decisions are immutable: there is no edit nor delete; a decision is annulled only by
recording another that supersedes it, and each one is superseded at most once. Only the team
that edits the project records them. Every record and every rejection is audited.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import date, datetime, timezone
from typing import Any

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.audit.application.record import audit
from backend.app.audit.domain.ports import AuditLog
from backend.app.risks.application.authority import edition
from backend.app.risks.application.trail import DECISION_ENTITY, audit_rejection
from backend.app.risks.application.view import DecisionResult, decision_view
from backend.app.risks.domain.decision import DecisionRecord
from backend.app.risks.domain.errors import (
    DecisionNotFound,
    Forbidden,
    InvalidField,
    ProjectNotFound,
    RiskError,
)
from backend.app.risks.domain.ports import DecisionRepository, RiskProject
from backend.app.study.domain.context import RequestContext


def _utc_today() -> date:
    return datetime.now(timezone.utc).date()


class RecordDecision:
    def __init__(
        self,
        repository: DecisionRepository,
        roles: ProjectRoleReader,
        audit_log: AuditLog,
        today: Callable[[], date] = _utc_today,
    ) -> None:
        self._repository = repository
        self._roles = roles
        self._audit_log = audit_log
        self._today = today

    def execute(
        self, context: RequestContext, code: str, data: Mapping[str, Any] | None
    ) -> DecisionResult:
        """Business rejections are returned (and audited); an unknown project or an unknown
        decision to supersede are raised."""
        project = self._repository.get_project(code, lock=True)
        if project is None:
            raise ProjectNotFound(code)
        body: Mapping[str, Any] = data if isinstance(data, Mapping) else {}
        supersedes = body.get("supersedes")
        action = "create" if supersedes is None else "supersede"
        roles = self._roles.roles_of(project.id, context.user_id)
        decision = edition(context, project, roles)
        if not decision.allowed:
            return self._reject(context, project, action, Forbidden(list(decision.who)))
        try:
            if not isinstance(data, Mapping):
                raise InvalidField("fields", "debe ser un objeto con los datos de la decisión")
            replaces = self._replaced(project, supersedes)
            record = DecisionRecord.record(
                project_id=project.id,
                summary=body.get("summary"),
                decided_by=body.get("decided_by"),
                decided_on=body.get("decided_on"),
                recorded_by=context.user_id,
                today=self._today(),
                replaces=replaces,
            )
        except DecisionNotFound:
            raise
        except RiskError as error:
            return self._reject(context, project, action, error)
        saved = self._repository.add(project.id, record)
        audit(
            self._audit_log,
            context,
            entity=DECISION_ENTITY,
            entity_id=saved.id,
            action=action,
            old_value=None if saved.supersedes is None else {"decision_id": saved.supersedes},
            new_value={
                "summary": saved.summary,
                "decided_by": saved.decided_by,
                "decided_on": saved.decided_on.isoformat(),
                "supersedes": saved.supersedes,
            },
            version=1,
        )
        return DecisionResult(decision_view(saved, editor=True), None)

    def _replaced(self, project: RiskProject, supersedes: Any) -> DecisionRecord | None:
        if supersedes is None:
            return None
        if not isinstance(supersedes, str) or not supersedes.strip():
            raise InvalidField("supersedes", "debe indicar la decisión que se sustituye")
        found = self._repository.get(project.id, supersedes.strip(), lock=True)
        if found is None:
            raise DecisionNotFound(supersedes)
        return found

    def _reject(
        self, context: RequestContext, project: RiskProject, action: str, error: RiskError
    ) -> DecisionResult:
        audit_rejection(
            self._audit_log,
            context,
            entity=DECISION_ENTITY,
            entity_id=project.code,
            action=action,
            error=error,
        )
        return DecisionResult(None, error)

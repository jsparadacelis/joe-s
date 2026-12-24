"""Move a deliverable through its documentary lifecycle (RGB-36).

A transition checks its own permission (the team edits; only the project's technical lead
approves; only its licensed signatory issues), writes the audit trail and, on issue, keeps an
immutable copy of the version. The issued copy is never rewritten: correcting opens version n+1.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from backend.app.access.application.actors import decide
from backend.app.access.domain.actions import Action as Permission
from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.audit.application.action_label import safe_action
from backend.app.audit.application.record import audit
from backend.app.audit.domain.event import Outcome
from backend.app.audit.domain.ports import AuditLog
from backend.app.deliverables.application.authority import approval, edition, issuing
from backend.app.deliverables.application.view import DeliverableView, view_for
from backend.app.deliverables.domain.deliverable import (
    Deliverable,
    Transition,
    allowed_transitions,
    required_permission,
)
from backend.app.deliverables.domain.errors import (
    DeliverableNotFound,
    Forbidden,
    InvalidTransition,
    ProjectNotFound,
)
from backend.app.deliverables.domain.ports import DeliverableRepository
from backend.app.study.domain.context import RequestContext

ENTITY = "deliverable"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class TransitionDeliverableResult:
    deliverable: DeliverableView | None
    error: Exception | None


class TransitionDeliverable:
    def __init__(
        self,
        repository: DeliverableRepository,
        roles: ProjectRoleReader,
        audit_log: AuditLog,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._repository = repository
        self._roles = roles
        self._audit_log = audit_log
        self._clock = clock

    def execute(
        self,
        context: RequestContext,
        code: str,
        deliverable_id: str,
        action: Any,
    ) -> TransitionDeliverableResult:
        project = self._repository.get_project(code, lock=True)
        if project is None:
            raise ProjectNotFound(code)
        deliverable = self._repository.get(project.id, deliverable_id, lock=True)
        if deliverable is None:
            raise DeliverableNotFound(deliverable_id)
        roles = self._roles.roles_of(project.id, context.user_id)
        label = safe_action(action, _ACTIONS)
        transition = _transition(label)
        if transition is None or transition not in allowed_transitions(deliverable.status):
            return self._reject(
                context,
                deliverable,
                label,
                InvalidTransition(deliverable.status, label),
            )
        permission = Permission(required_permission(transition).value)
        decision = decide(context, permission, project.id, project.current_phase, roles)
        if not decision.allowed:
            return self._reject(
                context, deliverable, transition.value, Forbidden(list(decision.who))
            )
        previous = {"status": deliverable.status.value, "version": deliverable.version}
        updated = deliverable.transition(transition, actor=context.user_id, at=self._clock())
        if transition is Transition.ISSUE:
            self._repository.save_version(updated)
        self._repository.save(updated)
        audit(
            self._audit_log,
            context,
            entity=ENTITY,
            entity_id=updated.id,
            action=transition.value,
            old_value=previous,
            new_value={"status": updated.status.value, "version": updated.version},
            version=updated.version,
        )
        return TransitionDeliverableResult(
            view_for(
                updated,
                editor=edition(context, project, roles).allowed,
                approver=approval(context, project, roles).allowed,
                issuer=issuing(context, project, roles).allowed,
            ),
            None,
        )

    def _reject(
        self,
        context: RequestContext,
        deliverable: Deliverable,
        action: str,
        error: Exception,
    ) -> TransitionDeliverableResult:
        code = error.code  # type: ignore[attr-defined]
        audit(
            self._audit_log,
            context,
            entity=ENTITY,
            entity_id=deliverable.id,
            action=action,
            old_value={"status": deliverable.status.value, "version": deliverable.version},
            new_value={"error": code},
            version=deliverable.version,
            outcome=Outcome.REJECTED,
        )
        return TransitionDeliverableResult(None, error)


_ACTIONS = tuple(transition.value for transition in Transition)


def _transition(action: str) -> Transition | None:
    try:
        return Transition(action)
    except ValueError:
        return None

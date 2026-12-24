"""Move a change request through its lifecycle (RGB-38).

The team analyzes and implements; only the project's director records the promoter's approval
or rejection, with its date and medium. Every transition and every refusal is audited with who,
what, when and version. A rejected change is never implemented.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from backend.app.access.application.actors import decide
from backend.app.access.domain.actions import Action as Permission
from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.audit.application.action_label import safe_action
from backend.app.audit.application.record import audit
from backend.app.audit.domain.event import Outcome
from backend.app.audit.domain.ports import AuditLog
from backend.app.changes.application.authority import deciding, edition
from backend.app.changes.application.view import ChangeRequestView, view_for
from backend.app.changes.domain.change_request import (
    ChangeRequest,
    Transition,
    allowed_transitions,
    required_permission,
)
from backend.app.changes.domain.errors import (
    ChangeError,
    ChangeRequestNotFound,
    Forbidden,
    InvalidTransition,
    ProjectNotFound,
)
from backend.app.changes.domain.ports import ChangeRequestRepository
from backend.app.study.domain.context import RequestContext

ENTITY = "change_request"


@dataclass(frozen=True)
class TransitionChangeRequestResult:
    change_request: ChangeRequestView | None
    error: Exception | None


class TransitionChangeRequest:
    def __init__(
        self,
        repository: ChangeRequestRepository,
        roles: ProjectRoleReader,
        audit_log: AuditLog,
    ) -> None:
        self._repository = repository
        self._roles = roles
        self._audit_log = audit_log

    def execute(
        self,
        context: RequestContext,
        code: str,
        change_request_id: str,
        action: Any,
        *,
        decision_date: Any = None,
        decision_medium: Any = None,
    ) -> TransitionChangeRequestResult:
        project = self._repository.get_project(code, lock=True)
        if project is None:
            raise ProjectNotFound(code)
        change = self._repository.get(project.id, change_request_id, lock=True)
        if change is None:
            raise ChangeRequestNotFound(change_request_id)
        label = safe_action(action, _ACTIONS)
        transition = _transition(label)
        if transition is None or transition not in allowed_transitions(change.status):
            return self._reject(context, change, label, InvalidTransition(change.status, label))
        roles = self._roles.roles_of(project.id, context.user_id)
        permission = Permission(required_permission(transition).value)
        decision = decide(context, permission, project.id, project.current_phase, roles)
        if not decision.allowed:
            return self._reject(context, change, transition.value, Forbidden(list(decision.who)))
        try:
            updated = change.transition(
                transition,
                actor=context.user_id,
                decision_date=decision_date,
                decision_medium=decision_medium,
            )
        except ChangeError as error:
            return self._reject(context, change, transition.value, error)
        self._repository.save(updated)
        audit(
            self._audit_log,
            context,
            entity=ENTITY,
            entity_id=updated.id,
            action=transition.value,
            old_value={"status": change.status.value, "version": change.version},
            new_value=_new_state(updated, transition),
            version=updated.version,
        )
        return TransitionChangeRequestResult(
            view_for(
                updated,
                editor=edition(context, project, roles).allowed,
                decider=deciding(context, project, roles).allowed,
            ),
            None,
        )

    def _reject(
        self,
        context: RequestContext,
        change: ChangeRequest,
        action: str,
        error: ChangeError,
    ) -> TransitionChangeRequestResult:
        audit(
            self._audit_log,
            context,
            entity=ENTITY,
            entity_id=change.id,
            action=action,
            old_value={"status": change.status.value, "version": change.version},
            new_value={"error": error.code},
            version=change.version,
            outcome=Outcome.REJECTED,
        )
        return TransitionChangeRequestResult(None, error)


def _new_state(change: ChangeRequest, transition: Transition) -> dict[str, Any]:
    state: dict[str, Any] = {"status": change.status.value, "version": change.version}
    if transition in (Transition.APPROVE, Transition.REJECT) and change.decision_date:
        state["decision_date"] = change.decision_date.isoformat()
    if transition in (Transition.APPROVE, Transition.REJECT) and change.decision_medium:
        state["decision_medium"] = change.decision_medium.value
    return state


_ACTIONS = tuple(transition.value for transition in Transition)


def _transition(action: str) -> Transition | None:
    try:
        return Transition(action)
    except ValueError:
        return None

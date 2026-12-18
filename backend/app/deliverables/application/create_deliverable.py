"""Create a deliverable of a project (RGB-36). Never changes the phase.

Only the team that edits the project creates documents; the call is audited with who, what,
when and version. No AI path reaches this use case.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.audit.application.record import audit
from backend.app.audit.domain.event import Outcome
from backend.app.audit.domain.ports import AuditLog
from backend.app.deliverables.application.authority import approval, edition, issuing
from backend.app.deliverables.application.view import DeliverableView, view_for
from backend.app.deliverables.domain.deliverable import Deliverable
from backend.app.deliverables.domain.errors import (
    DeliverableError,
    Forbidden,
    InvalidField,
    ProjectNotFound,
)
from backend.app.deliverables.domain.ports import DeliverableProject, DeliverableRepository
from backend.app.study.domain.context import RequestContext

ENTITY = "deliverable"


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def snapshot(deliverable: Deliverable) -> dict[str, Any]:
    return {
        "name": deliverable.name,
        "folder_link": deliverable.folder_link,
        "phase": deliverable.phase,
        "status": deliverable.status.value,
        "version": deliverable.version,
    }


@dataclass(frozen=True)
class CreateDeliverableResult:
    deliverable: DeliverableView | None
    error: Exception | None


class CreateDeliverable:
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
        self, context: RequestContext, code: str, data: Mapping[str, Any] | None
    ) -> CreateDeliverableResult:
        """Business rejections are returned (and audited); only an unknown project is raised."""
        project = self._repository.get_project(code, lock=True)
        if project is None:
            raise ProjectNotFound(code)
        roles = self._roles.roles_of(project.id, context.user_id)
        decision = edition(context, project, roles)
        if not decision.allowed:
            return self._reject(context, project, Forbidden(list(decision.who)))
        try:
            if not isinstance(data, Mapping):
                raise InvalidField("fields", "debe ser un objeto con los datos del entregable")
            deliverable = Deliverable.create(
                project_id=project.id,
                name=data.get("name"),
                folder_link=data.get("folder_link"),
                phase=project.current_phase,
                author=context.user_id,
            )
        except DeliverableError as error:
            return self._reject(context, project, error)
        saved = self._repository.add(project.id, deliverable)
        audit(
            self._audit_log,
            context,
            entity=ENTITY,
            entity_id=saved.id,
            action="create",
            old_value={"phase": project.current_phase},
            new_value=snapshot(saved),
            version=saved.version,
        )
        return CreateDeliverableResult(
            view_for(
                saved,
                editor=True,  # the edition check above already passed
                approver=approval(context, project, roles).allowed,
                issuer=issuing(context, project, roles).allowed,
            ),
            None,
        )

    def _reject(
        self, context: RequestContext, project: DeliverableProject, error: DeliverableError
    ) -> CreateDeliverableResult:
        audit(
            self._audit_log,
            context,
            entity=ENTITY,
            entity_id=project.code,
            action="create",
            old_value={"phase": project.current_phase},
            new_value={"error": error.code},
            outcome=Outcome.REJECTED,
        )
        return CreateDeliverableResult(None, error)

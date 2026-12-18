"""Edit a deliverable (RGB-36): name and official folder link.

Issued, final and archived documents are locked. Every edit and every rejection is audited.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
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
    DeliverableNotFound,
    Forbidden,
    InvalidField,
    ProjectNotFound,
)
from backend.app.deliverables.domain.ports import DeliverableRepository
from backend.app.study.domain.context import RequestContext

ENTITY = "deliverable"
EDITABLE_FIELDS = ("name", "folder_link")


@dataclass(frozen=True)
class EditDeliverableResult:
    deliverable: DeliverableView | None
    error: Exception | None


class EditDeliverable:
    def __init__(
        self, repository: DeliverableRepository, roles: ProjectRoleReader, audit_log: AuditLog
    ) -> None:
        self._repository = repository
        self._roles = roles
        self._audit_log = audit_log

    def execute(
        self,
        context: RequestContext,
        code: str,
        deliverable_id: str,
        fields: Mapping[str, Any] | None,
    ) -> EditDeliverableResult:
        project = self._repository.get_project(code, lock=True)
        if project is None:
            raise ProjectNotFound(code)
        deliverable = self._repository.get(project.id, deliverable_id, lock=True)
        if deliverable is None:
            raise DeliverableNotFound(deliverable_id)
        roles = self._roles.roles_of(project.id, context.user_id)
        decision = edition(context, project, roles)
        if not decision.allowed:
            return self._reject(context, deliverable, Forbidden(list(decision.who)))
        try:
            update = _editable(fields)
            edited = deliverable.edit(**update)
        except DeliverableError as error:
            return self._reject(context, deliverable, error)
        self._repository.save(edited)
        audit(
            self._audit_log,
            context,
            entity=ENTITY,
            entity_id=edited.id,
            action="update",
            old_value={name: getattr(deliverable, name) for name in update},
            new_value=update,
            version=edited.version,
        )
        return EditDeliverableResult(
            view_for(
                edited,
                editor=True,
                approver=approval(context, project, roles).allowed,
                issuer=issuing(context, project, roles).allowed,
            ),
            None,
        )

    def _reject(
        self,
        context: RequestContext,
        deliverable: Deliverable,
        error: DeliverableError,
    ) -> EditDeliverableResult:
        audit(
            self._audit_log,
            context,
            entity=ENTITY,
            entity_id=deliverable.id,
            action="update",
            old_value={"status": deliverable.status.value, "version": deliverable.version},
            new_value={"error": error.code},
            version=deliverable.version,
            outcome=Outcome.REJECTED,
        )
        return EditDeliverableResult(None, error)


def _editable(fields: Mapping[str, Any] | None) -> dict[str, Any]:
    if not isinstance(fields, Mapping) or not fields:
        raise InvalidField("fields", "no hay cambios que guardar")
    for name in fields:
        if name not in EDITABLE_FIELDS:
            raise InvalidField(name, "no existe o no se puede editar aquí")
    return dict(fields)

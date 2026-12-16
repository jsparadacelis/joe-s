"""Edit the form of a change request (RGB-38).

Approved, rejected and implemented changes are locked. Every edit and every rejection is
audited with the old and new values of the fields that changed.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.audit.application.record import audit
from backend.app.audit.domain.event import Outcome
from backend.app.audit.domain.ports import AuditLog
from backend.app.changes.application.authority import deciding, edition
from backend.app.changes.application.documents import check_deliverables
from backend.app.changes.application.view import ChangeRequestView, view_for
from backend.app.changes.domain.change_request import ChangeRequest
from backend.app.changes.domain.errors import (
    ChangeError,
    ChangeRequestNotFound,
    Forbidden,
    InvalidField,
    ProjectNotFound,
)
from backend.app.changes.domain.ports import ChangeRequestRepository, DeliverableDirectory
from backend.app.study.domain.context import RequestContext

ENTITY = "change_request"


@dataclass(frozen=True)
class EditChangeRequestResult:
    change_request: ChangeRequestView | None
    error: Exception | None


class EditChangeRequest:
    def __init__(
        self,
        repository: ChangeRequestRepository,
        deliverables: DeliverableDirectory,
        roles: ProjectRoleReader,
        audit_log: AuditLog,
    ) -> None:
        self._repository = repository
        self._deliverables = deliverables
        self._roles = roles
        self._audit_log = audit_log

    def execute(
        self,
        context: RequestContext,
        code: str,
        change_request_id: str,
        fields: Any,
    ) -> EditChangeRequestResult:
        project = self._repository.get_project(code, lock=True)
        if project is None:
            raise ProjectNotFound(code)
        change = self._repository.get(project.id, change_request_id, lock=True)
        if change is None:
            raise ChangeRequestNotFound(change_request_id)
        roles = self._roles.roles_of(project.id, context.user_id)
        decision = edition(context, project, roles)
        if not decision.allowed:
            return self._reject(context, change, Forbidden(list(decision.who)))
        try:
            if not isinstance(fields, Mapping):
                raise InvalidField("fields", "no hay cambios que guardar")
            edited = change.edit(**fields)
            if "affected_documents" in fields:
                check_deliverables(edited, self._deliverables)
        except ChangeError as error:
            return self._reject(context, change, error)
        self._repository.save(edited)
        audit(
            self._audit_log,
            context,
            entity=ENTITY,
            entity_id=edited.id,
            action="update",
            old_value={name: change.form_value(name) for name in fields},
            new_value={name: edited.form_value(name) for name in fields},
            version=edited.version,
        )
        return EditChangeRequestResult(
            view_for(edited, editor=True, decider=deciding(context, project, roles).allowed),
            None,
        )

    def _reject(
        self, context: RequestContext, change: ChangeRequest, error: ChangeError
    ) -> EditChangeRequestResult:
        audit(
            self._audit_log,
            context,
            entity=ENTITY,
            entity_id=change.id,
            action="update",
            old_value={"status": change.status.value, "version": change.version},
            new_value={"error": error.code},
            version=change.version,
            outcome=Outcome.REJECTED,
        )
        return EditChangeRequestResult(None, error)

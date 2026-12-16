"""Create a change request of a project (RGB-38). Never changes the project's phase.

Only the team that edits the project proposes changes; the call is audited with who, what,
when and version. No AI path reaches this use case.
"""

from __future__ import annotations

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
from backend.app.changes.domain.errors import ChangeError, Forbidden, ProjectNotFound
from backend.app.changes.domain.ports import (
    ChangeProject,
    ChangeRequestRepository,
    DeliverableDirectory,
)
from backend.app.study.domain.context import RequestContext

ENTITY = "change_request"


def snapshot(change: ChangeRequest) -> dict[str, Any]:
    return {**change.form(), "status": change.status.value, "version": change.version}


@dataclass(frozen=True)
class CreateChangeRequestResult:
    change_request: ChangeRequestView | None
    error: Exception | None


class CreateChangeRequest:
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

    def execute(self, context: RequestContext, code: str, data: Any) -> CreateChangeRequestResult:
        """Business rejections are returned (and audited); only an unknown project is raised."""
        project = self._repository.get_project(code, lock=True)
        if project is None:
            raise ProjectNotFound(code)
        roles = self._roles.roles_of(project.id, context.user_id)
        decision = edition(context, project, roles)
        if not decision.allowed:
            return self._reject(context, project, Forbidden(list(decision.who)))
        try:
            change = ChangeRequest.create(project_id=project.id, data=data)
            check_deliverables(change, self._deliverables)
        except ChangeError as error:
            return self._reject(context, project, error)
        saved = self._repository.add(project.id, change)
        audit(
            self._audit_log,
            context,
            entity=ENTITY,
            entity_id=saved.id,
            action="create",
            new_value=snapshot(saved),
            version=saved.version,
        )
        return CreateChangeRequestResult(
            view_for(
                saved,
                editor=True,  # the edition check above already passed
                decider=deciding(context, project, roles).allowed,
            ),
            None,
        )

    def _reject(
        self, context: RequestContext, project: ChangeProject, error: ChangeError
    ) -> CreateChangeRequestResult:
        audit(
            self._audit_log,
            context,
            entity=ENTITY,
            entity_id=project.code,
            action="create",
            new_value={"error": error.code},
            outcome=Outcome.REJECTED,
        )
        return CreateChangeRequestResult(None, error)

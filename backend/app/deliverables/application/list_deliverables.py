"""List the deliverables of a project (RGB-36). Read-only: nothing is saved.

The permissions of each document are decided here, by the central policy, not by the client.
"""

from __future__ import annotations

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.deliverables.application.authority import approval, edition, issuing
from backend.app.deliverables.application.view import DeliverableView, view_for
from backend.app.deliverables.domain.errors import ProjectNotFound
from backend.app.deliverables.domain.ports import DeliverableRepository
from backend.app.study.domain.context import RequestContext


class ListDeliverables:
    def __init__(self, repository: DeliverableRepository, roles: ProjectRoleReader) -> None:
        self._repository = repository
        self._roles = roles

    def read(self, context: RequestContext, code: str) -> list[DeliverableView]:
        project = self._repository.get_project(code)
        if project is None:
            raise ProjectNotFound(code)
        roles = self._roles.roles_of(project.id, context.user_id)
        editor = edition(context, project, roles).allowed
        approver = approval(context, project, roles).allowed
        issuer = issuing(context, project, roles).allowed
        return [
            view_for(deliverable, editor=editor, approver=approver, issuer=issuer)
            for deliverable in self._repository.list(project.id)
        ]

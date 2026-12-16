"""List the change requests of a project (RGB-38). Read-only: nothing is saved.

The permissions of each change are decided here, by the central policy, not by the client.
"""

from __future__ import annotations

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.changes.application.authority import deciding, edition
from backend.app.changes.application.view import ChangeRequestView, view_for
from backend.app.changes.domain.errors import ProjectNotFound
from backend.app.changes.domain.ports import ChangeRequestRepository
from backend.app.study.domain.context import RequestContext


class ListChangeRequests:
    def __init__(self, repository: ChangeRequestRepository, roles: ProjectRoleReader) -> None:
        self._repository = repository
        self._roles = roles

    def read(self, context: RequestContext, code: str) -> list[ChangeRequestView]:
        project = self._repository.get_project(code)
        if project is None:
            raise ProjectNotFound(code)
        roles = self._roles.roles_of(project.id, context.user_id)
        editor = edition(context, project, roles).allowed
        decider = deciding(context, project, roles).allowed
        return [
            view_for(change, editor=editor, decider=decider)
            for change in self._repository.list(project.id)
        ]

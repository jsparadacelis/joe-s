"""Read the municipal procedure of a project (RGB-37). Any member of the study may read."""

from __future__ import annotations

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.municipal.application.authority import edition
from backend.app.municipal.application.view import MunicipalView, view_for
from backend.app.municipal.domain.errors import ProjectNotFound
from backend.app.municipal.domain.ports import MunicipalRepository
from backend.app.study.domain.context import RequestContext


class GetMunicipalProcedure:
    def __init__(self, repository: MunicipalRepository, roles: ProjectRoleReader) -> None:
        self._repository = repository
        self._roles = roles

    def read(self, context: RequestContext, code: str) -> MunicipalView | None:
        project = self._repository.get_project(code)
        if project is None:
            raise ProjectNotFound(code)
        procedure = self._repository.get(project.id)
        if procedure is None:
            return None
        roles = self._roles.roles_of(project.id, context.user_id)
        editor = edition(context, project, roles).allowed
        return view_for(procedure, can_edit_project=editor)

"""List the approved decisions of a project (RGB-39). Read-only: any member of the study."""

from __future__ import annotations

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.risks.application.authority import edition
from backend.app.risks.application.view import DecisionView, decision_view
from backend.app.risks.domain.errors import ProjectNotFound
from backend.app.risks.domain.ports import DecisionRepository
from backend.app.study.domain.context import RequestContext


class ListDecisions:
    def __init__(self, repository: DecisionRepository, roles: ProjectRoleReader) -> None:
        self._repository = repository
        self._roles = roles

    def read(self, context: RequestContext, code: str) -> list[DecisionView]:
        project = self._repository.get_project(code)
        if project is None:
            raise ProjectNotFound(code)
        roles = self._roles.roles_of(project.id, context.user_id)
        editor = edition(context, project, roles).allowed
        return [
            decision_view(decision, editor=editor) for decision in self._repository.list(project.id)
        ]

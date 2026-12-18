"""List the risks and issues of a project (RGB-39). Read-only: any member of the study.

The permissions of each item are decided here, by the central policy, not by the client.
"""

from __future__ import annotations

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.risks.application.authority import edition
from backend.app.risks.application.view import RiskView, risk_view
from backend.app.risks.domain.errors import ProjectNotFound
from backend.app.risks.domain.ports import RiskRepository
from backend.app.study.domain.context import RequestContext


class ListRisks:
    def __init__(self, repository: RiskRepository, roles: ProjectRoleReader) -> None:
        self._repository = repository
        self._roles = roles

    def read(self, context: RequestContext, code: str) -> list[RiskView]:
        project = self._repository.get_project(code)
        if project is None:
            raise ProjectNotFound(code)
        roles = self._roles.roles_of(project.id, context.user_id)
        editor = edition(context, project, roles).allowed
        return [risk_view(risk, editor=editor) for risk in self._repository.list(project.id)]

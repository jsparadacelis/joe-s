"""Read the municipal procedure of a project (RGB-37). Any member of the study may read.

Without a procedure yet, `can_present` tells the screen whether the person may present it.
"""

from __future__ import annotations

from datetime import date

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.municipal.application.authority import MUNICIPAL_PHASE, edition
from backend.app.municipal.application.view import MunicipalView, view_for
from backend.app.municipal.domain.errors import ProjectNotFound
from backend.app.municipal.domain.ports import MunicipalRepository
from backend.app.study.domain.context import RequestContext
from backend.app.timing.domain.ports import PauseRepository
from backend.app.timing.domain.time_tracking import PauseReason


class GetMunicipalProcedure:
    def __init__(
        self,
        repository: MunicipalRepository,
        roles: ProjectRoleReader,
        pauses: PauseRepository,
    ) -> None:
        self._repository = repository
        self._roles = roles
        self._pauses = pauses

    def read(self, context: RequestContext, code: str) -> MunicipalView | None:
        project = self._repository.get_project(code)
        if project is None:
            raise ProjectNotFound(code)
        procedure = self._repository.get(project.id)
        if procedure is None:
            return None
        roles = self._roles.roles_of(project.id, context.user_id)
        editor = edition(context, project, roles).allowed
        return view_for(
            procedure, can_edit_project=editor, expected_answer=self._expected_answer(project.id)
        )

    def _expected_answer(self, project_id: str) -> date | None:
        pause = self._pauses.get_open_pause(project_id)
        if pause is None or pause.reason is not PauseReason.AUTHORITY_WAIT:
            return None
        return pause.expected_resumption

    def can_present(self, context: RequestContext, code: str) -> bool:
        """Only the team that edits the project, in phase 4, while nothing is presented."""
        project = self._repository.get_project(code)
        if project is None:
            raise ProjectNotFound(code)
        if project.current_phase != MUNICIPAL_PHASE:
            return False
        if self._repository.get(project.id) is not None:
            return False
        roles = self._roles.roles_of(project.id, context.user_id)
        return edition(context, project, roles).allowed

"""Read the preliminary package (RGB-35). Read-only: nothing is saved.

In phase 3 the package is the live draft; from phase 4 on the frozen version 1 is returned as
it was (never rebuilt from the draft). Permissions are decided here, by the central policy.
"""

from __future__ import annotations

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.preliminary.application.authority import edition, promotion
from backend.app.preliminary.application.view import frozen_view, live_view
from backend.app.preliminary.domain.errors import PackageNotFound, ProjectNotFound
from backend.app.preliminary.domain.ports import PreliminaryPackages
from backend.app.preliminary.domain.preliminary_package import (
    PRELIMINARY_PACKAGE_KEY,
    PRELIMINARY_PHASE,
    ProjectPackage,
)
from backend.app.study.domain.context import RequestContext


class GetPackage:
    def __init__(self, packages: PreliminaryPackages, roles: ProjectRoleReader) -> None:
        self._packages = packages
        self._roles = roles

    def read(self, context: RequestContext, code: str) -> ProjectPackage:
        project = self._packages.get_project(code)
        if project is None:
            raise ProjectNotFound(code)
        if project.current_phase < PRELIMINARY_PHASE:
            raise PackageNotFound()
        if project.current_phase > PRELIMINARY_PHASE:
            frozen = self._packages.get_frozen(project.id, PRELIMINARY_PHASE)
            if frozen is not None and PRELIMINARY_PACKAGE_KEY in frozen:
                return frozen_view(project, frozen)
            # Left phase 3 before RGB-35 (generic promotion): the draft, read-only.
            stored = self._packages.get_package(project.id)
            return live_view(project, stored, editor=False, promoter=False)
        roles = self._roles.roles_of(project.id, context.user_id)
        return live_view(
            project,
            self._packages.get_package(project.id),
            editor=edition(context, project, roles).allowed,
            promoter=promotion(context, project, roles).allowed,
        )

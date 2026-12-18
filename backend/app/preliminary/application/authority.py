"""What the person may do with the package, asked to the central policy (never by role)."""

from __future__ import annotations

from backend.app.access.application.actors import decide
from backend.app.access.domain.actions import Action as Permission
from backend.app.access.domain.policy import Decision
from backend.app.access.domain.project_roles import ProjectRole
from backend.app.preliminary.domain.ports import PackageProject
from backend.app.preliminary.domain.preliminary_package import PRELIMINARY_PHASE
from backend.app.study.domain.context import RequestContext


def edition(
    context: RequestContext, project: PackageProject, roles: frozenset[ProjectRole]
) -> Decision:
    """Saving the package is an edition of the project, not the phase's promotion authority."""
    return decide(context, Permission.EDIT_PROJECT, project.id, PRELIMINARY_PHASE, roles)


def promotion(
    context: RequestContext, project: PackageProject, roles: frozenset[ProjectRole]
) -> Decision:
    """Only the project director of that project promotes phase 3 (RGB-4 matrix)."""
    return decide(context, Permission.PROMOTE, project.id, PRELIMINARY_PHASE, roles)

"""Ask the central policy what the person may do with the municipal procedure."""

from __future__ import annotations

from backend.app.access.application.actors import decide
from backend.app.access.domain.actions import Action as Permission
from backend.app.access.domain.policy import Decision
from backend.app.access.domain.project_roles import ProjectRole
from backend.app.municipal.domain.ports import MunicipalProject
from backend.app.study.domain.context import RequestContext

MUNICIPAL_PHASE = 4


def edition(
    context: RequestContext, project: MunicipalProject, roles: frozenset[ProjectRole]
) -> Decision:
    """Recording the municipal procedure is an edition of the project (same team as RGB-35)."""
    return decide(context, Permission.EDIT_PROJECT, project.id, project.current_phase, roles)

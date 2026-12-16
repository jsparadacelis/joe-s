"""Ask the central policy whether the person may write the risk register (never by role)."""

from __future__ import annotations

from backend.app.access.application.actors import decide
from backend.app.access.domain.actions import Action as Permission
from backend.app.access.domain.policy import Decision
from backend.app.access.domain.project_roles import ProjectRole
from backend.app.risks.domain.ports import RiskProject
from backend.app.study.domain.context import RequestContext


def edition(
    context: RequestContext, project: RiskProject, roles: frozenset[ProjectRole]
) -> Decision:
    """Recording, accepting, dismissing, closing risks and recording decisions is an edition
    of the project (same team as RGB-35 and RGB-36)."""
    return decide(context, Permission.EDIT_PROJECT, project.id, project.current_phase, roles)

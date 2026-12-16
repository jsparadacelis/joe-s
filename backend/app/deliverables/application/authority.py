"""Ask the central policy what the person may do with a deliverable (never by role)."""

from __future__ import annotations

from backend.app.access.application.actors import decide
from backend.app.access.domain.actions import Action as Permission
from backend.app.access.domain.policy import Decision
from backend.app.access.domain.project_roles import ProjectRole
from backend.app.deliverables.domain.ports import DeliverableProject
from backend.app.study.domain.context import RequestContext


def edition(
    context: RequestContext, project: DeliverableProject, roles: frozenset[ProjectRole]
) -> Decision:
    """Creating and editing documents is an edition of the project (same team as RGB-35)."""
    return decide(context, Permission.EDIT_PROJECT, project.id, project.current_phase, roles)


def approval(
    context: RequestContext, project: DeliverableProject, roles: frozenset[ProjectRole]
) -> Decision:
    """Only the project's technical lead approves; management cannot substitute."""
    return decide(context, Permission.APPROVE_DOCUMENT, project.id, project.current_phase, roles)


def issuing(
    context: RequestContext, project: DeliverableProject, roles: frozenset[ProjectRole]
) -> Decision:
    """Only the project's licensed signatory issues; management cannot substitute."""
    return decide(context, Permission.ISSUE_DOCUMENT, project.id, project.current_phase, roles)

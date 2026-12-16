"""Ask the central policy what the person may do with a change request (never by role)."""

from __future__ import annotations

from backend.app.access.application.actors import decide
from backend.app.access.domain.actions import Action as Permission
from backend.app.access.domain.policy import Decision
from backend.app.access.domain.project_roles import ProjectRole
from backend.app.changes.domain.ports import ChangeProject
from backend.app.study.domain.context import RequestContext


def edition(
    context: RequestContext, project: ChangeProject, roles: frozenset[ProjectRole]
) -> Decision:
    """Creating, editing, analyzing and implementing are an edition of the project."""
    return decide(context, Permission.EDIT_PROJECT, project.id, project.current_phase, roles)


def deciding(
    context: RequestContext, project: ChangeProject, roles: frozenset[ProjectRole]
) -> Decision:
    """Only the project's director records the promoter's decision; no substitution."""
    return decide(
        context, Permission.RECORD_CHANGE_DECISION, project.id, project.current_phase, roles
    )

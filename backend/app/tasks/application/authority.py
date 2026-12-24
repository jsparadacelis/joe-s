"""Ask the central policy whether the person may write the task board or its WIP limit."""

from __future__ import annotations

from backend.app.access.application.actors import decide
from backend.app.access.domain.actions import Action
from backend.app.access.domain.policy import Decision
from backend.app.access.domain.project_roles import ProjectRole
from backend.app.study.domain.context import RequestContext
from backend.app.tasks.domain.ports import TaskProject


def edition(
    context: RequestContext, project: TaskProject, roles: frozenset[ProjectRole]
) -> Decision:
    """Tasks, commitments and miss causes are an edition of the project (RGB-40)."""
    return decide(context, Action.EDIT_PROJECT, project.id, project.current_phase, roles)


def wip_edition(
    context: RequestContext, project: TaskProject, roles: frozenset[ProjectRole]
) -> Decision:
    """The WIP limit has the same authority as pausing the project."""
    return decide(context, Action.EDIT_WIP_LIMIT, project.id, project.current_phase, roles)

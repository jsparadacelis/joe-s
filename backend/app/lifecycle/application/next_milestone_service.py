"""Read and change a project's next milestone (RGB-11). Project data, never a phase change.

Rejections are returned (not raised) so the transaction commits and the attempt stays in the
audit log, as in the promotion. Only an unknown project is raised.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from backend.app.access.application.actors import decide
from backend.app.access.domain.actions import Action as Permission
from backend.app.access.domain.policy import Decision
from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.audit.application.record import audit
from backend.app.audit.domain.event import Outcome
from backend.app.audit.domain.ports import AuditLog
from backend.app.lifecycle.domain.errors import (
    BusinessError,
    MilestoneFieldError,
    NoMilestoneAuthority,
    ProjectNotFound,
)
from backend.app.lifecycle.domain.next_milestone import NextMilestone
from backend.app.lifecycle.domain.ports import LifecycleRepository
from backend.app.lifecycle.domain.project import Project
from backend.app.study.domain.context import RequestContext

_ACTION = "set_next_milestone"


@dataclass(frozen=True)
class MilestoneView:
    name: str | None
    due_on: date | None
    # Computed by the server from the person's authority; the client never decides it.
    can_edit: bool


@dataclass(frozen=True)
class MilestoneChange:
    view: MilestoneView | None = None
    error: BusinessError | None = None


def _values(name: str | None, due_on: date | None) -> dict[str, Any]:
    return {"name": name, "due_on": None if due_on is None else due_on.isoformat()}


class NextMilestoneService:
    def __init__(
        self, repo: LifecycleRepository, audit_log: AuditLog, project_roles: ProjectRoleReader
    ) -> None:
        self._repo = repo
        self._audit_log = audit_log
        self._project_roles = project_roles

    def read(self, context: RequestContext, code: str) -> MilestoneView:
        project = self._load(code, lock=False)
        allowed = self._decide(context, project).allowed
        return MilestoneView(project.next_milestone, project.next_milestone_on, allowed)

    def change(self, context: RequestContext, code: str, name: Any, due_on: Any) -> MilestoneChange:
        """Order of checks: project (raised), authority, fields."""
        project = self._load(code, lock=True)
        decision = self._decide(context, project)
        if not decision.allowed:
            return self._reject(context, project, NoMilestoneAuthority(list(decision.who)))
        try:
            milestone = NextMilestone.from_input(name, due_on)
        except MilestoneFieldError as error:
            return self._reject(context, project, error)

        self._repo.set_next_milestone(project.id, milestone)
        self._audit(
            context,
            project,
            new=_values(milestone.name, milestone.due_on),
        )
        return MilestoneChange(view=MilestoneView(milestone.name, milestone.due_on, True))

    def _load(self, code: str, *, lock: bool) -> Project:
        project = self._repo.get_project(code, lock=lock)
        if project is None:
            raise ProjectNotFound(code)
        return project

    def _decide(self, context: RequestContext, project: Project) -> Decision:
        roles = self._project_roles.roles_of(project.id, context.user_id)
        return decide(
            context, Permission.EDIT_NEXT_MILESTONE, project.id, project.current_phase, roles
        )

    def _reject(
        self, context: RequestContext, project: Project, error: BusinessError
    ) -> MilestoneChange:
        self._audit(context, project, new={"error": error.code}, outcome=Outcome.REJECTED)
        return MilestoneChange(error=error)

    def _audit(
        self,
        context: RequestContext,
        project: Project,
        *,
        new: Any,
        outcome: Outcome = Outcome.OK,
    ) -> None:
        audit(
            self._audit_log,
            context,
            entity="project",
            entity_id=project.code,
            action=_ACTION,
            old_value=_values(project.next_milestone, project.next_milestone_on),
            new_value=new,
            outcome=outcome,
        )

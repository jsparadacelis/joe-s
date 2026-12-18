"""Edit the preliminary package (RGB-35): the draft kept in `preliminary_packages`.

Never changes the phase of the project. Only the team writes it: no AI path exists here.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.audit.application.record import audit
from backend.app.audit.domain.event import Outcome
from backend.app.audit.domain.ports import AuditLog
from backend.app.lifecycle.domain.errors import NoAuthority
from backend.app.preliminary.application.authority import edition, promotion
from backend.app.preliminary.application.view import live_view
from backend.app.preliminary.domain.errors import (
    InvalidPackageRequest,
    PackageFieldError,
    PackageNotEditable,
    ProjectNotFound,
)
from backend.app.preliminary.domain.ports import PackageProject, PreliminaryPackages
from backend.app.preliminary.domain.preliminary_package import (
    PRELIMINARY_PHASE,
    ProjectPackage,
    build_package,
    validate_package_update,
)
from backend.app.study.domain.context import RequestContext

ENTITY = "preliminary_package"
_INPUT_ERRORS = (PackageFieldError, InvalidPackageRequest)


@dataclass(frozen=True)
class UpdatePackageResult:
    package: ProjectPackage | None
    error: Exception | None


class UpdatePackage:
    def __init__(
        self, packages: PreliminaryPackages, roles: ProjectRoleReader, audit_log: AuditLog
    ) -> None:
        self._packages = packages
        self._roles = roles
        self._audit_log = audit_log

    def execute(self, context: RequestContext, code: str, fields: Any) -> UpdatePackageResult:
        """Business rejections are returned (and audited); only an unknown project is raised.

        Order of checks: project (locked), phase 3, edition of the project, validation.
        """
        project = self._packages.get_project(code, lock=True)
        if project is None:
            raise ProjectNotFound(code)
        if project.current_phase != PRELIMINARY_PHASE:
            return self._reject(context, project, PackageNotEditable())
        roles = self._roles.roles_of(project.id, context.user_id)
        decision = edition(context, project, roles)
        if not decision.allowed:
            return self._reject(
                context, project, NoAuthority(PRELIMINARY_PHASE, list(decision.who))
            )
        try:
            update = validate_package_update(fields)
        except _INPUT_ERRORS as error:
            return self._reject(context, project, error)
        if update.get("client_approval") is not None:
            # Whoever records (or changes) the approval date is the person asking, never a
            # value sent by the client.
            update["client_approval"] = {
                **update["client_approval"],
                "registered_by": context.user_id,
            }

        stored = build_package(self._packages.get_package(project.id))
        merged = {**stored, **update}
        self._packages.save_package(project.id, merged)
        audit(
            self._audit_log,
            context,
            entity=ENTITY,
            entity_id=code,
            action="update",
            old_value={name: stored[name] for name in update},
            new_value=update,
        )
        view = live_view(
            project,
            merged,
            editor=True,  # the editor passed the edition check in phase 3
            promoter=promotion(context, project, roles).allowed,
        )
        return UpdatePackageResult(view, None)

    def _reject(
        self, context: RequestContext, project: PackageProject, error: Exception
    ) -> UpdatePackageResult:
        audit(
            self._audit_log,
            context,
            entity=ENTITY,
            entity_id=project.code,
            action="update",
            old_value={"phase": project.current_phase},
            new_value={"error": error.code},  # type: ignore[attr-defined]
            outcome=Outcome.REJECTED,
        )
        return UpdatePackageResult(None, error)

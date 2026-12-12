"""Promote the project from phase 3 to 4 · Proyecto básico (RGB-35).

The package is finalized as the deliverable of phase 3; the promotion service (RGB-9) freezes
it as version 1, moves the project and audits the promotion. This module does not duplicate the
service: it only prepares the content and asks it to promote.

Only this explicit act changes the phase; no AI path reaches it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.audit.application.record import audit
from backend.app.audit.domain.event import Outcome
from backend.app.audit.domain.ports import AuditLog
from backend.app.lifecycle.application.promotion_service import PromotionService, Transition
from backend.app.lifecycle.domain.errors import NoAuthority
from backend.app.preliminary.application.authority import promotion
from backend.app.preliminary.application.view import frozen_view
from backend.app.preliminary.domain.errors import (
    IncompletePackage,
    PackageNotEditable,
    ProjectNotFound,
    PromotionRejected,
)
from backend.app.preliminary.domain.ports import PackageProject, PreliminaryPackages
from backend.app.preliminary.domain.preliminary_package import (
    PRELIMINARY_PACKAGE_KEY,
    PRELIMINARY_PHASE,
    ProjectPackage,
    build_package,
    completeness,
)
from backend.app.study.domain.context import RequestContext

ENTITY = "preliminary_package"


@dataclass(frozen=True)
class PromotePackageResult:
    package: ProjectPackage | None
    transition: Transition | None
    error: Exception | None


class PromotePackage:
    def __init__(
        self,
        packages: PreliminaryPackages,
        roles: ProjectRoleReader,
        promotion_service: PromotionService,
        audit_log: AuditLog,
    ) -> None:
        self._packages = packages
        self._roles = roles
        self._promotion = promotion_service
        self._audit_log = audit_log

    def execute(self, context: RequestContext, code: str) -> PromotePackageResult:
        """Business rejections are returned (and audited); an unknown project is raised.

        Order of checks: project (locked), phase 3, authority, service preconditions,
        completeness.
        """
        project = self._packages.get_project(code, lock=True)
        if project is None:
            raise ProjectNotFound(code)
        if project.current_phase != PRELIMINARY_PHASE:
            return self._reject(context, project, PackageNotEditable())
        roles = self._roles.roles_of(project.id, context.user_id)
        decision = promotion(context, project, roles)
        if not decision.allowed:
            return self._reject(
                context, project, NoAuthority(PRELIMINARY_PHASE, list(decision.who))
            )

        if (error := self._promotion.check_promotable(context, code)) is not None:
            return self._reject(context, project, error)

        package = build_package(self._packages.get_package(project.id))
        if missing := completeness(package).missing:
            return self._reject(context, project, IncompletePackage(missing))

        content: dict[str, Any] = {PRELIMINARY_PACKAGE_KEY: package}
        self._packages.finalize(project.id, content)
        transition = self._promotion.promote(context, code)
        if not transition.ok:
            # The content is already finalized: raise so the transaction rolls back as a whole.
            raise PromotionRejected(transition.error)  # type: ignore[arg-type]

        audit(
            self._audit_log,
            context,
            entity=ENTITY,
            entity_id=code,
            action="freeze",
            old_value={"phase": PRELIMINARY_PHASE},
            new_value={"frozen_version": transition.frozen_version},
            version=transition.frozen_version,
        )
        frozen = frozen_view(
            PackageProject(project.id, project.code, transition.current_phase), content
        )
        return PromotePackageResult(frozen, transition, None)

    def _reject(
        self, context: RequestContext, project: PackageProject, error: Exception
    ) -> PromotePackageResult:
        audit(
            self._audit_log,
            context,
            entity=ENTITY,
            entity_id=project.code,
            action="promote",
            old_value={"phase": project.current_phase},
            new_value={"error": error.code},  # type: ignore[attr-defined]
            outcome=Outcome.REJECTED,
        )
        return PromotePackageResult(None, None, error)

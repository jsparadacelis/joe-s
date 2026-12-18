"""How a preliminary package is shown to a person: live in phase 3, frozen afterwards."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from backend.app.preliminary.domain.ports import PackageProject
from backend.app.preliminary.domain.preliminary_package import (
    FROZEN_PACKAGE_VERSION,
    PRELIMINARY_PACKAGE_KEY,
    PackagePermissions,
    ProjectPackage,
    build_package,
    completeness,
    package_permissions,
)


def live_view(
    project: PackageProject, stored: Mapping[str, Any], *, editor: bool, promoter: bool
) -> ProjectPackage:
    package = build_package(stored)
    found = completeness(package)
    return ProjectPackage(
        code=project.code,
        phase=project.current_phase,
        frozen_version=None,
        fields=package,
        completeness=found,
        permissions=package_permissions(
            phase=project.current_phase, editor=editor, promoter=promoter, completeness=found
        ),
    )


def frozen_view(project: PackageProject, frozen: Mapping[str, Any]) -> ProjectPackage:
    package = build_package(frozen.get(PRELIMINARY_PACKAGE_KEY))
    return ProjectPackage(
        code=project.code,
        phase=project.current_phase,
        frozen_version=FROZEN_PACKAGE_VERSION,
        fields=package,
        completeness=completeness(package),
        permissions=PackagePermissions(can_edit=False, can_promote=False),
    )

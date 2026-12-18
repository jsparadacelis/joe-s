"""Validator of the phase 3 exit deliverable: same requirements as the package promotion, so
the generic promotion route cannot skip the package."""

from __future__ import annotations

from typing import Any

from backend.app.preliminary.domain.preliminary_package import (
    PRELIMINARY_PACKAGE_KEY,
    build_package,
    completeness,
)


class PreliminaryPackageValidator:
    def validate(self, content: dict[str, Any]) -> list[str]:
        return completeness(build_package(content.get(PRELIMINARY_PACKAGE_KEY))).missing

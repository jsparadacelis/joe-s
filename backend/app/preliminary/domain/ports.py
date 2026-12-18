"""Ports of the preliminary context."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol


@dataclass(frozen=True)
class PackageProject:
    id: str
    code: str
    current_phase: int


class PreliminaryPackages(Protocol):
    def get_project(self, code: str, *, lock: bool = False) -> PackageProject | None:
        """The project of the study; `lock` serializes concurrent writers (edit, promotion)
        of the same project until commit."""
        ...

    def get_package(self, project_id: str) -> dict[str, Any]:
        """The package draft ({} when there is none)."""
        ...

    def save_package(self, project_id: str, package: dict[str, Any]) -> None:
        """Replace the whole draft (created if missing). Never touches the deliverables."""
        ...

    def finalize(self, project_id: str, content: dict[str, Any]) -> None:
        """Replace the phase 3 exit deliverable content and leave it complete and approved."""
        ...

    def get_frozen(self, project_id: str, phase: int) -> dict[str, Any] | None:
        """Content of the latest frozen version of the phase, or None when there is none."""
        ...

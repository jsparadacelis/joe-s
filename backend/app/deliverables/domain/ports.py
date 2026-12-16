"""Ports of the deliverables context."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from backend.app.deliverables.domain.deliverable import Deliverable


@dataclass(frozen=True)
class DeliverableProject:
    id: str
    code: str
    current_phase: int


class DeliverableRepository(Protocol):
    def get_project(self, code: str, *, lock: bool = False) -> DeliverableProject | None:
        """The project of the study; `lock` serializes concurrent writers until commit."""
        ...

    def list(self, project_id: str) -> list[Deliverable]:
        """The deliverables of the project, in creation order."""
        ...

    def get(
        self, project_id: str, deliverable_id: str, *, lock: bool = False
    ) -> Deliverable | None: ...

    def add(self, project_id: str, deliverable: Deliverable) -> Deliverable:
        """Insert the document and return it with the id assigned by the database."""
        ...

    def save(self, deliverable: Deliverable) -> None:
        """Update the live row (creation and edits never touch the stored versions)."""
        ...

    def save_version(self, deliverable: Deliverable) -> None:
        """Keep an immutable copy of this version in `deliverable_versions`."""
        ...

    def versions(self, deliverable_id: str) -> list[Deliverable]:
        """The immutable copies, in version order."""
        ...

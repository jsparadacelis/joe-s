"""Ports of the changes context."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from backend.app.changes.domain.change_request import ChangeRequest


@dataclass(frozen=True)
class ChangeProject:
    id: str
    code: str
    current_phase: int


class ChangeRequestRepository(Protocol):
    def get_project(self, code: str, *, lock: bool = False) -> ChangeProject | None:
        """The project of the study; `lock` serializes concurrent writers until commit."""
        ...

    def list(self, project_id: str) -> list[ChangeRequest]:
        """The change requests of the project, in creation order."""
        ...

    def get(
        self, project_id: str, change_request_id: str, *, lock: bool = False
    ) -> ChangeRequest | None:
        """None when the id is unknown, of another project or not a valid id."""
        ...

    def add(self, project_id: str, change: ChangeRequest) -> ChangeRequest:
        """Insert the change and return it with the id assigned by the database."""
        ...

    def save(self, change: ChangeRequest) -> None:
        """Update the row in place (never deleted)."""
        ...


class DeliverableDirectory(Protocol):
    def deliverable_ids(self, project_id: str) -> frozenset[str]:
        """The ids of the RGB-36 deliverables of the project."""
        ...

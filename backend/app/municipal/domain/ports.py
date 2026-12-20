"""Ports of the municipal procedure context (RGB-37)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from backend.app.municipal.domain.procedure import (
    MunicipalProcedure,
    Requirement,
    RequirementTask,
)


@dataclass(frozen=True)
class MunicipalProject:
    id: str
    code: str
    study_id: str
    current_phase: int


@dataclass(frozen=True)
class IssuedDeliverableRef:
    """An issued deliverable eligible to open the correction version."""

    id: str
    version: int
    phase: int


class MunicipalRepository(Protocol):
    def get_project(self, code: str, *, lock: bool = False) -> MunicipalProject | None:
        """The project of the study; `lock` serializes concurrent writers until commit."""
        ...

    def get(self, project_id: str, *, lock: bool = False) -> MunicipalProcedure | None:
        """The project's procedure with its requirements and tasks, in creation order."""
        ...

    def add(self, project_id: str, procedure: MunicipalProcedure) -> MunicipalProcedure:
        """Insert the procedure and return it with the id assigned by the database."""
        ...

    def save(self, procedure: MunicipalProcedure) -> None:
        """Update the procedure's status, license, dates and version."""
        ...

    def add_requirement(self, procedure_id: str, requirement: Requirement) -> Requirement:
        """Insert a requirement and its tasks, assigning their database ids."""
        ...

    def save_requirement(self, requirement: Requirement) -> None:
        """Update the requirement's status, completion date and version."""
        ...

    def save_task(self, requirement_id: str, task: RequirementTask) -> None:
        """Update a task's done flag."""
        ...

    def get_issued_deliverable(
        self, project_id: str, deliverable_id: str | None = None
    ) -> IssuedDeliverableRef | None:
        """The given issued deliverable, or the latest issued one of the project if omitted."""
        ...

    def open_correction(
        self, project_id: str, deliverable_id: str, actor: str, at: datetime
    ) -> int:
        """Move the issued deliverable to a corrected version n+1 and return the new version."""
        ...

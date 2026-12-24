"""Ports of the tasks context (RGB-40)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Protocol

from backend.app.tasks.domain.commitment import Commitment
from backend.app.tasks.domain.task import Task


@dataclass(frozen=True)
class TaskProject:
    id: str
    code: str
    current_phase: int
    wip_limit: int


class TaskRepository(Protocol):
    def get_project(self, code: str, *, lock: bool = False) -> TaskProject | None:
        """The project of the study; `lock` serializes concurrent writers until commit."""
        ...

    def set_wip_limit(self, project_id: str, limit: int) -> None: ...

    def list_tasks(self, project_id: str) -> list[Task]:
        """The project's tasks in creation order."""
        ...

    def get_task(self, project_id: str, task_id: str, *, lock: bool = False) -> Task | None: ...

    def add_task(self, project_id: str, task: Task) -> Task:
        """Insert the task and return it with the id assigned by the database."""
        ...

    def save_task(self, task: Task) -> None:
        """Update the mutable fields of a task."""
        ...

    def is_member(self, member_id: str) -> bool:
        """Whether this is a non-revoked member of the current study."""
        ...

    def list_commitments(self, project_id: str) -> list[Commitment]:
        """The project's commitments in creation order."""
        ...

    def get_commitment(
        self,
        project_id: str,
        task_id: str,
        week_start: date,
        *,
        lock: bool = False,
    ) -> Commitment | None: ...

    def add_commitment(self, project_id: str, commitment: Commitment) -> Commitment:
        """Insert the commitment and return it with the id assigned by the database."""
        ...

    def save_commitment(self, commitment: Commitment) -> None:
        """Update the mutable fields of a commitment."""
        ...

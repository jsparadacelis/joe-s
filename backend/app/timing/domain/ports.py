"""Ports of the timing use cases: pauses, their notices and the project's timing."""

from __future__ import annotations

from datetime import date
from typing import Protocol

from backend.app.access.domain.project_roles import ProjectRole
from backend.app.study.domain.context import RequestContext
from backend.app.timing.domain.notice import PausedProject
from backend.app.timing.domain.pause import NewPause, PausableProject, Pause
from backend.app.timing.domain.project_timing import TimingRecord


class PauseRepository(Protocol):
    def get_project(self, code: str, *, lock: bool = True) -> PausableProject | None:
        """The project of the study; locked for the current transaction unless `lock` is off."""
        ...

    def get_open_pause(self, project_id: str) -> Pause | None: ...

    def add(self, new: NewPause) -> Pause: ...

    def close(self, pause_id: str, resumed_on: date, closed_by: str) -> Pause: ...

    def set_paused(self, project_id: str, paused: bool) -> None:
        """Keeps `projects.paused` in step with the open pause."""
        ...

    def list_pauses(self, project_id: str) -> list[Pause]:
        """Newest first: the open pause (if any) and then the closed ones."""
        ...


class OverduePauseReader(Protocol):
    def list_overdue(self, today: date) -> list[PausedProject]:
        """Open pauses of the study whose expected resumption is before `today`, with their
        project."""
        ...


class RoleDirectory(Protocol):
    def roles_by_project(
        self, context: RequestContext, project_ids: list[str]
    ) -> dict[str, frozenset[ProjectRole]]:
        """The functions the person holds in each project, in one read; a project without
        entry means no function."""
        ...


class ProjectTimingReader(Protocol):
    def find(self, code: str) -> TimingRecord | None:
        """The project of the study with its plan, phase entries and pauses; None if unknown."""
        ...

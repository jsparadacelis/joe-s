"""Ports of the export context."""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from backend.app.export.domain.snapshot import StudySnapshot
from backend.app.opportunity.domain.project_sheet import ProjectSheet
from backend.app.study.domain.context import RequestContext


class StudySnapshotReader(Protocol):
    def read(self) -> StudySnapshot:
        """Every exported entity of the study, read at one instant under row-level security."""
        ...


class SheetReader(Protocol):
    def read(self, context: RequestContext, code: str) -> ProjectSheet:
        """The project sheet as the screen shows it (live, or the frozen version 1)."""
        ...


class SheetPdfRenderer(Protocol):
    def render(self, sheet: ProjectSheet, exported_at: datetime) -> bytes: ...

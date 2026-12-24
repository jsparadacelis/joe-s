"""The weekly report and the record of each run of the agent (RGB-42)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

AGENT = "weekly_report_writer"
DRAFT = "draft"


@dataclass(frozen=True)
class WeeklyReport:
    """One report per study and week, identified by its Monday."""

    week_start: date
    status: str
    version: int
    content: Mapping[str, Any]
    run_id: str
    generated_at: datetime
    instructions_version: str
    model: str

    @property
    def is_draft(self) -> bool:
        return self.status == DRAFT


@dataclass(frozen=True)
class NewRun:
    week_start: date
    instructions_version: str
    requested_model: str
    input: Mapping[str, Any]
    started_by: str
    started_at: datetime


@dataclass(frozen=True)
class RunResult:
    """How a run ended: `failure_reason` is None when it produced a draft. `failure_detail` is
    for whoever maintains the platform and is never shown in the application."""

    finished_at: datetime
    output: str | None = None
    model: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    failure_reason: str | None = None
    failure_detail: str | None = None


@dataclass(frozen=True)
class ProjectText:
    """What the server adds to a report by code when it is returned."""

    name: str
    next_milestone: str | None

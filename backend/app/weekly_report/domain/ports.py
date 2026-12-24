"""Ports of the weekly report (RGB-42).

The readers of other contexts are narrow on purpose: this context can look at the projects, and
has no port through which it could change one.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Protocol

from backend.app.weekly_report.domain.report import (
    NewRun,
    ProjectText,
    RunResult,
    WeeklyReport,
)


@dataclass(frozen=True)
class WriterReply:
    """A complete answer of the model, not checked yet."""

    text: str
    model: str  # the one that really answered
    input_tokens: int | None = None
    output_tokens: int | None = None


class WriterFailure(Exception):
    """The model gave no usable answer. `reason` is a code, `detail` stays in the run log."""

    def __init__(self, reason: str, detail: str = "", reply: WriterReply | None = None) -> None:
        self.reason = reason
        self.detail = detail
        self.reply = reply
        super().__init__(reason)


class DraftWriter(Protocol):
    @property
    def model(self) -> str: ...

    def write(self, instructions: str, payload: Mapping[str, Any]) -> WriterReply:
        """One draft for the packet; `WriterFailure` when there is no complete answer."""
        ...


class WeeklyReports(Protocol):
    def get(self, week_start: date, *, lock: bool = False) -> WeeklyReport | None: ...

    def list(self) -> list[WeeklyReport]:
        """Newest week first."""
        ...

    def save_draft(
        self, week_start: date, content: Mapping[str, Any], run_id: str, generated_at: datetime
    ) -> WeeklyReport | None:
        """Create the draft of the week or replace it; None if it is no longer a draft."""
        ...

    def project_texts(self, codes: list[str]) -> dict[str, ProjectText]:
        """Current name and next milestone of those projects of the study."""
        ...


class AiRuns(Protocol):
    def interrupt_stale(self, week_start: date, started_before: datetime, now: datetime) -> int:
        """Close as failed the runs of the week whose process died."""
        ...

    def start(self, run: NewRun) -> str | None:
        """Record the run and return its id; None if the week already has one running."""
        ...

    def finish(self, run_id: str, result: RunResult) -> bool:
        """Close a running run, once; False if it was already closed."""
        ...

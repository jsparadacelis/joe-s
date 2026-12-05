"""Portfolio queries: the studio's projects with their derived status."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timezone

from backend.app.portfolio.domain.errors import ProjectNotFound
from backend.app.portfolio.domain.ports import ProjectReader
from backend.app.portfolio.domain.project import ProjectRecord, days_since, status_of
from backend.app.timing.domain.pause import days_past
from backend.app.timing.domain.time_tracking import (
    PauseReason,
    PauseSpan,
    phase_spans_from_entries,
    summarize_time,
)


@dataclass(frozen=True)
class PortfolioPause:
    reason: str
    expected_resumption: date
    overdue: bool
    days_overdue: int


@dataclass(frozen=True)
class PortfolioEntry:
    code: str
    name: str
    phase: int
    status: str
    next_milestone: str | None
    owner_id: str | None
    days_since_update: int | None
    pause: PortfolioPause | None = None
    next_milestone_date: date | None = None
    owner_name: str | None = None
    phase_weeks: "PortfolioPhaseWeeks | None" = None


@dataclass(frozen=True)
class PortfolioPhaseWeeks:
    active: float
    planned: int


@dataclass(frozen=True)
class Portfolio:
    as_of: date
    entries: list[PortfolioEntry]


@dataclass(frozen=True)
class ProjectSummary:
    code: str
    name: str
    current_phase: int
    project_type: str | None = None


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _pause_of(record: ProjectRecord, today: date) -> PortfolioPause | None:
    if record.pause_reason is None or record.pause_expected_resumption is None:
        return None
    late = days_past(record.pause_expected_resumption, today)
    return PortfolioPause(record.pause_reason, record.pause_expected_resumption, late > 0, late)


def _phase_timing(
    record: ProjectRecord, today: date
) -> tuple[PortfolioPhaseWeeks | None, str | None]:
    """Return current-phase weeks and its traffic light when source data is complete."""
    if record.current_phase == 0 or record.plan_weeks is None:
        return None, None
    has_open_pause = any(end is None for _, end, _ in record.pause_spans)
    if record.paused and not has_open_pause:
        return None, None
    if not any(phase == record.current_phase for phase, _ in record.phase_entries):
        return None, None
    try:
        pauses = [
            PauseSpan(start, end, PauseReason(reason)) for start, end, reason in record.pause_spans
        ]
        summary = summarize_time(
            phase_spans_from_entries(record.phase_entries),
            pauses,
            plan_weeks=record.plan_weeks,
            as_of=today,
        )
    except (TypeError, ValueError):
        return None, None
    if summary.current_phase != record.current_phase:
        return None, None
    phase = summary.phases[record.current_phase - 1]
    if phase.active_days < 0:
        return None, None
    plan_days = phase.plan_weeks * 7
    light = (
        "red"
        if phase.active_days > plan_days
        else "amber"
        if phase.active_days * 5 >= plan_days * 4
        else "green"
    )
    return PortfolioPhaseWeeks(float(phase.active_weeks), phase.plan_weeks), light


class PortfolioQueries:
    def __init__(self, reader: ProjectReader, clock: Callable[[], datetime] = _utc_now) -> None:
        self._reader = reader
        self._clock = clock

    def portfolio(self) -> Portfolio:
        now = self._clock()
        today = now.astimezone(timezone.utc).date()
        entries = [
            self._entry(record, today, now)
            for record in sorted(self._reader.list_projects(), key=lambda r: r.code)
        ]
        return Portfolio(as_of=today, entries=entries)

    @staticmethod
    def _entry(record: ProjectRecord, today: date, now: datetime) -> PortfolioEntry:
        phase_weeks, calculated_light = _phase_timing(record, today)
        return PortfolioEntry(
            code=record.code,
            name=record.name,
            phase=record.current_phase,
            status=status_of(record, calculated_light),
            next_milestone=record.next_milestone,
            owner_id=record.responsible_id,
            days_since_update=days_since(record.sheet_updated_at, now),
            pause=_pause_of(record, today),
            next_milestone_date=record.next_milestone_date,
            owner_name=record.owner_name,
            phase_weeks=phase_weeks,
        )

    def project(self, code: str) -> ProjectSummary:
        record = self._reader.find(code)
        if record is None:
            raise ProjectNotFound(code)
        return ProjectSummary(record.code, record.name, record.current_phase, record.project_type)

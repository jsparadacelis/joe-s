"""Portfolio queries: the studio's projects with their derived status."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal

from backend.app.portfolio.domain.errors import ProjectNotFound
from backend.app.portfolio.domain.ports import ProjectReader
from backend.app.portfolio.domain.project import (
    ProjectRecord,
    days_since,
    is_active,
    last_update,
    status_of,
)
from backend.app.timing.domain.pause import days_past
from backend.app.timing.domain.traffic_light import clock_day, phase_consumption


@dataclass(frozen=True)
class PortfolioPause:
    reason: str
    expected_resumption: date
    overdue: bool
    days_overdue: int


@dataclass(frozen=True)
class PortfolioPhaseWeeks:
    """Active weeks spent in the current phase (one decimal) against the weeks planned for it."""

    active: Decimal
    planned: int


@dataclass(frozen=True)
class PortfolioEntry:
    code: str
    name: str
    phase: int
    status: str
    next_milestone: str | None
    owner_id: str | None
    days_since_update: int
    active: bool = False
    pause: PortfolioPause | None = None
    # The calculated light behind «En riesgo»: kept while paused. `None` (together with
    # `phase_weeks`) for an opportunity and for a started project without a plan.
    traffic_light: str | None = None
    next_milestone_on: date | None = None
    phase_weeks: PortfolioPhaseWeeks | None = None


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
    # RGB-16 audit fix: a do-not-pursue decision still in force, and why.
    discarded: bool = False
    discard_reason: str | None = None


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _pause_of(record: ProjectRecord, today: date) -> PortfolioPause | None:
    if record.pause_reason is None or record.pause_expected_resumption is None:
        return None
    late = days_past(record.pause_expected_resumption, today)
    return PortfolioPause(record.pause_reason, record.pause_expected_resumption, late > 0, late)


class PortfolioQueries:
    def __init__(self, reader: ProjectReader, clock: Callable[[], datetime] = _utc_now) -> None:
        self._reader = reader
        self._clock = clock

    def portfolio(self) -> Portfolio:
        now = self._clock()
        today = clock_day(now)
        entries = [self._entry(record, now, today) for record in self._sorted_projects()]
        return Portfolio(as_of=today, entries=entries)

    def _sorted_projects(self) -> list[ProjectRecord]:
        return sorted(self._reader.list_projects(), key=lambda r: r.code)

    @staticmethod
    def _entry(record: ProjectRecord, now: datetime, today: date) -> PortfolioEntry:
        consumption = phase_consumption(record.clock, today)
        light = None if consumption is None else consumption.traffic_light
        weeks = (
            None
            if consumption is None
            else PortfolioPhaseWeeks(consumption.active_weeks, consumption.plan_weeks)
        )
        return PortfolioEntry(
            code=record.code,
            name=record.name,
            phase=record.current_phase,
            status=status_of(record, light),
            next_milestone=record.next_milestone,
            next_milestone_on=record.next_milestone_on,
            owner_id=record.responsible_id,
            days_since_update=days_since(last_update(record), now),
            active=is_active(record, light),
            pause=_pause_of(record, today),
            traffic_light=None if light is None else light.value,
            phase_weeks=weeks,
        )

    def project(self, code: str) -> ProjectSummary:
        record = self._reader.find(code)
        if record is None:
            raise ProjectNotFound(code)
        return ProjectSummary(
            record.code,
            record.name,
            record.current_phase,
            record.project_type,
            discarded=record.discarded,
            discard_reason=record.discard_reason if record.discarded else None,
        )

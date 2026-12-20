"""The traffic light of a project, calculated from the active weeks of its current phase.

Pure Python. The light is never set by hand: it compares the active time spent in the current
phase (the clock of `time_tracking`) with the weeks the baseline plan gives that phase.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from fractions import Fraction

from backend.app.shared.clock import studio_today
from backend.app.timing.domain.time_tracking import (
    DAYS_PER_WEEK,
    FIRST_PLANNED_PHASE,
    InvalidSpan,
    PauseSpan,
    PhaseSpan,
    summarize_time,
    to_weeks,
)


class TrafficLight(str, Enum):
    GREEN = "green"
    AMBER = "amber"
    RED = "red"


def consumption_traffic_light(
    active_weeks: int | Fraction | Decimal, plan_weeks: int
) -> TrafficLight:
    """Red above the plan, amber from 80 % of it, green otherwise (green without a plan)."""
    if plan_weeks <= 0:
        return TrafficLight.GREEN
    if active_weeks > plan_weeks:
        return TrafficLight.RED
    if active_weeks * 5 >= plan_weeks * 4:
        return TrafficLight.AMBER
    return TrafficLight.GREEN


def clock_day(moment: datetime) -> date:
    """The single place that turns an instant into a clock day: the Madrid calendar day."""
    return studio_today(moment)


@dataclass(frozen=True)
class PhaseClock:
    """What the clock needs: when the current phase was entered, the plan and its pauses."""

    phase: int
    entered_at: datetime
    plan_weeks: tuple[int, ...]  # the 7 weeks of the baseline plan
    pauses: tuple[PauseSpan, ...]  # those of the current phase


@dataclass(frozen=True)
class PhaseConsumption:
    phase: int
    active_days: int
    plan_weeks: int

    @property
    def active_weeks(self) -> Decimal:
        """Weeks with one decimal: what is shown."""
        return to_weeks(self.active_days)

    @property
    def traffic_light(self) -> TrafficLight:
        """Decided with the exact days, not with the rounded weeks that are shown."""
        return consumption_traffic_light(Fraction(self.active_days, DAYS_PER_WEEK), self.plan_weeks)


def phase_consumption(clock: PhaseClock | None, as_of: date) -> PhaseConsumption | None:
    """Active days of the current phase, or None when it cannot be calculated.

    None without a clock, in phase 0 (no clock) and with incoherent data: one badly recorded
    project must not break the whole portfolio.
    """
    if clock is None or clock.phase < FIRST_PLANNED_PHASE:
        return None
    try:
        summary = summarize_time(
            [PhaseSpan(clock.phase, clock_day(clock.entered_at))],
            list(clock.pauses),
            plan_weeks=clock.plan_weeks,
            as_of=as_of,
        )
    except (InvalidSpan, ValueError):
        return None
    phase = summary.phases[clock.phase - 1]
    return PhaseConsumption(clock.phase, phase.active_days, phase.plan_weeks)

"""Read model of a project for the portfolio, and the rules that derive its status."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from backend.app.lifecycle.domain.project import activation_gaps
from backend.app.shared.clock import studio_today
from backend.app.timing.domain.traffic_light import PhaseClock, TrafficLight


@dataclass(frozen=True)
class ProjectRecord:
    code: str
    name: str
    current_phase: int
    paused: bool
    next_milestone: str | None
    responsible_id: str | None
    updated_at: datetime
    # The project's open pause, if it has a row in `pauses`.
    pause_reason: str | None = None
    pause_expected_resumption: date | None = None
    # Typology of the project's opportunity (value of the enum), if it has one.
    project_type: str | None = None
    # Date of the project's latest successful audit event (any entity), if it has one.
    last_audited_at: datetime | None = None
    # Due date of the next milestone (RGB-11), if it has one.
    next_milestone_on: date | None = None
    # Whether a do-not-pursue decision keeps the project out of the lists (RGB-11), and why.
    discarded: bool = False
    discard_reason: str | None = None
    # The clock of the current phase (RGB-11 slice C), if it has a plan and an entry into it.
    clock: PhaseClock | None = None


def status_of(record: ProjectRecord, light: TrafficLight | None) -> str:
    """`no_plan` (phase 0), `paused`, the calculated traffic light, or `unknown`."""
    if record.current_phase == 0:
        return "no_plan"
    if record.paused:
        return "paused"
    if light is not None:
        return light.value
    return "unknown"


def is_active(record: ProjectRecord, light: TrafficLight | None) -> bool:
    """Whether the project meets the activation criteria of the PRD.

    The rule lives in the lifecycle (`activation_gaps`) so the domain, the portfolio summary and
    the database CHECK never diverge. A paused project keeps counting while it keeps the data.
    `light` is the calculated one: without it (no plan) the project is not active.
    """
    return not activation_gaps(
        record.current_phase, record.responsible_id, record.next_milestone, light
    )


def days_since(updated_at: datetime, now: datetime) -> int:
    """Whole Madrid calendar days between the update and now, never negative."""
    days = (studio_today(now) - studio_today(updated_at)).days
    return max(days, 0)


def last_update(record: ProjectRecord) -> datetime:
    """The latest successful audit event of the project, or the row's update without one."""
    return record.updated_at if record.last_audited_at is None else record.last_audited_at

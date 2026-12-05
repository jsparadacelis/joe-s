"""Read model of a project for the portfolio, and the rules that derive its status."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone


@dataclass(frozen=True)
class ProjectRecord:
    code: str
    name: str
    current_phase: int
    paused: bool
    traffic_light: str | None
    next_milestone: str | None
    responsible_id: str | None
    updated_at: datetime
    # The project's open pause, if it has a row in `pauses`.
    pause_reason: str | None = None
    pause_expected_resumption: date | None = None
    # Typology of the project's opportunity (value of the enum), if it has one.
    project_type: str | None = None
    # Data from the editable phase-1 exit deliverable.
    sheet_updated_at: datetime | None = None
    next_milestone_date: date | None = None
    owner_name: str | None = None
    # Immutable baseline and event history used by the active phase clock.
    project_id: str | None = None
    plan_weeks: tuple[int, ...] | None = None
    phase_entries: tuple[tuple[int, date], ...] = ()
    pause_spans: tuple[tuple[date, date | None, str], ...] = ()


def status_of(record: ProjectRecord, calculated_light: str | None = None) -> str:
    """`no_plan`, `paused`, a timing-derived traffic light, or `unknown`."""
    if record.current_phase == 0:
        return "no_plan"
    has_open_pause = any(end is None for _, end, _ in record.pause_spans)
    if has_open_pause:
        return "paused"
    # The boolean is a mirrored cache. If it disagrees with pause history, fail closed.
    if record.paused:
        return "unknown"
    if calculated_light in ("green", "amber", "red"):
        return calculated_light
    return "unknown"


def days_since(updated_at: datetime | None, now: datetime) -> int | None:
    """Whole UTC calendar days since a known update, never negative."""
    if updated_at is None:
        return None
    days = (now.astimezone(timezone.utc).date() - updated_at.astimezone(timezone.utc).date()).days
    return max(days, 0)

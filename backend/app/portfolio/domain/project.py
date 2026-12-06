"""Read model of a project for the portfolio, and the rules that derive its status."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone

from backend.app.lifecycle.domain.project import activation_gaps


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
    # Date of the project's latest successful audit event (any entity), if it has one.
    last_audited_at: datetime | None = None
    # Due date of the next milestone (RGB-11), if it has one.
    next_milestone_on: date | None = None


_TRAFFIC_LIGHTS = ("green", "amber", "red")


def status_of(record: ProjectRecord) -> str:
    """`no_plan` (phase 0), `paused`, the stored traffic light, or `unknown`."""
    if record.current_phase == 0:
        return "no_plan"
    if record.paused:
        return "paused"
    if record.traffic_light in _TRAFFIC_LIGHTS:
        return record.traffic_light
    return "unknown"


def traffic_light_of(record: ProjectRecord) -> str | None:
    """The stored light of a started project, kept while it is paused; `None` otherwise.

    It is what «En riesgo» counts (amber or red), so a paused project still counts.
    """
    if record.current_phase == 0 or record.traffic_light not in _TRAFFIC_LIGHTS:
        return None
    return record.traffic_light


def is_active(record: ProjectRecord) -> bool:
    """Whether the project meets the activation criteria of the PRD.

    The rule lives in the lifecycle (`activation_gaps`) so the domain, the portfolio summary and
    the database CHECK never diverge. A paused project keeps counting while it keeps the data.
    """
    return not activation_gaps(
        record.current_phase, record.responsible_id, record.next_milestone, record.traffic_light
    )


def days_since(updated_at: datetime, now: datetime) -> int:
    """Whole UTC calendar days between the update and now, never negative."""
    days = (now.astimezone(timezone.utc).date() - updated_at.astimezone(timezone.utc).date()).days
    return max(days, 0)


def last_update(record: ProjectRecord) -> datetime:
    """The latest successful audit event of the project, or the row's update without one."""
    return record.updated_at if record.last_audited_at is None else record.last_audited_at

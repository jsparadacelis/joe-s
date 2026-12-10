"""Notices shown inside the app (RGB-21). Today only one kind: an open pause past its expected
resumption. Computed on read for the given day; nothing is stored, so the delay grows each day
and the notice goes away when the pause is resumed or its date moved.

Pure domain: "today" is always injected.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date

from backend.app.timing.domain.pause import Pause
from backend.app.timing.domain.time_tracking import PauseReason

PAUSE_OVERDUE = "pause_overdue"


@dataclass(frozen=True)
class PausedProject:
    """An open pause with what the notice shows of its project."""

    project_id: str
    project_code: str
    project_name: str
    # The project's current phase.
    phase: int
    pause: Pause


@dataclass(frozen=True)
class PauseOverdueNotice:
    project_code: str
    project_name: str
    phase: int
    reason: PauseReason
    expected_resumption: date
    days_overdue: int
    kind: str = PAUSE_OVERDUE

    @classmethod
    def of(cls, paused: PausedProject, today: date) -> PauseOverdueNotice | None:
        """The notice for `today`, or None if the pause is closed or not yet overdue."""
        pause = paused.pause
        if not pause.overdue(today):
            return None
        return cls(
            project_code=paused.project_code,
            project_name=paused.project_name,
            phase=paused.phase,
            reason=pause.reason,
            expected_resumption=pause.expected_resumption,
            days_overdue=pause.days_overdue(today),
        )


def sort_notices(notices: Iterable[PauseOverdueNotice]) -> list[PauseOverdueNotice]:
    """Most overdue first; on a tie, by project code."""
    return sorted(notices, key=lambda n: (-n.days_overdue, n.project_code))

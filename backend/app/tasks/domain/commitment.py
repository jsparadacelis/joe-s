"""Weekly commitments of tasks (RGB-40). Pure rules, no I/O, no AI.

Weeks run Monday to Sunday in the studio's calendar; `week_start` identifies a week by its
Monday. A commitment is withdrawn only before Friday of its week (kept as a row with
`withdrawn_at`, and reused if committed again). From Friday on an active unfulfilled
commitment accepts the reason it was missed. A commitment is fulfilled when the task was
finished in that week or before it (even if a reason was already recorded).
"""

from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from typing import Any

from backend.app.shared.text import is_storable
from backend.app.tasks.domain.errors import (
    CommitmentAlreadyFulfilled,
    CommitmentNotActive,
    InvalidField,
    MissCauseTooEarly,
    WithdrawalClosed,
)
from backend.app.tasks.domain.task import Task, TaskStatus

__all__ = [
    "CAUSE_LIMIT",
    "Commitment",
    "allowed_commitment_week",
    "can_record_cause",
    "can_withdraw",
    "committable_weeks",
    "parse_week_start",
    "week_end",
    "week_start_of",
]

CAUSE_LIMIT = 1000
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


def week_start_of(day: date) -> date:
    """Monday of the week containing `day`."""
    return day - timedelta(days=day.weekday())


def week_end(week_start: date) -> date:
    """Sunday of that week."""
    return week_start + timedelta(days=6)


def parse_week_start(field: str, value: Any) -> date:
    """An ISO Monday (a `date` is accepted as is)."""
    if isinstance(value, datetime):
        raise InvalidField(field, "debe ser una fecha con formato AAAA-MM-DD")
    if isinstance(value, date):
        parsed = value
    elif isinstance(value, str) and _ISO_DATE.fullmatch(value.strip()):
        try:
            parsed = date.fromisoformat(value.strip())
        except ValueError:
            raise InvalidField(field, "no es una fecha que exista") from None
    else:
        raise InvalidField(field, "debe ser una fecha con formato AAAA-MM-DD")
    if parsed.isoweekday() != 1:
        raise InvalidField(field, "debe ser un lunes")
    return parsed


def allowed_commitment_week(today: date, week_start: date) -> bool:
    """Only the current week or the next one can be committed."""
    current = week_start_of(today)
    return week_start in (current, current + timedelta(days=7))


def committable_weeks(
    task: Task,
    *,
    can_edit_project: bool,
    current_phase: int,
    today: date,
    committed_weeks: Collection[date] = (),
) -> tuple[date, ...]:
    """Current and next week still open to commit on this task, by the same rules as CommitTask."""
    if not can_edit_project or task.phase != current_phase:
        return ()
    if task.status not in (TaskStatus.TODO, TaskStatus.IN_PROGRESS):
        return ()
    current = week_start_of(today)
    already = set(committed_weeks)
    return tuple(week for week in (current, current + timedelta(days=7)) if week not in already)


def can_withdraw(week_start: date, today: date) -> bool:
    """Withdrawal is open Monday to Thursday, before Friday of the commitment's week."""
    return today < week_start + timedelta(days=4)


def can_record_cause(week_start: date, today: date) -> bool:
    """The miss reason can be recorded from Friday of the commitment's week on."""
    return today >= week_start + timedelta(days=4)


def _required(field: str, value: Any, limit: int = 200) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InvalidField(field, "es obligatorio")
    text = value.strip()
    if not is_storable(text):
        raise InvalidField(field, "contiene caracteres no permitidos")
    if len(text) > limit:
        raise InvalidField(field, f"admite como máximo {limit} caracteres")
    return text


@dataclass(frozen=True)
class Commitment:
    id: str
    project_id: str
    task_id: str
    week_start: date
    committed_by: str
    committed_at: datetime
    withdrawn_at: datetime | None
    miss_cause: str | None
    cause_recorded_by: str | None
    cause_recorded_at: datetime | None
    version: int

    @property
    def active(self) -> bool:
        return self.withdrawn_at is None

    @classmethod
    def commit(
        cls,
        *,
        project_id: str,
        task_id: str,
        week_start: Any,
        committed_by: Any,
        now: datetime,
    ) -> Commitment:
        return cls(
            id="",
            project_id=_required("project_id", project_id, 64),
            task_id=_required("task_id", task_id, 64),
            week_start=parse_week_start("week_start", week_start),
            committed_by=_required("committed_by", committed_by),
            committed_at=now,
            withdrawn_at=None,
            miss_cause=None,
            cause_recorded_by=None,
            cause_recorded_at=None,
            version=1,
        )

    def withdraw(self, now: datetime, today: date) -> Commitment:
        if not self.active:
            raise CommitmentNotActive(self.week_start)
        if not can_withdraw(self.week_start, today):
            raise WithdrawalClosed(self.week_start)
        return replace(self, withdrawn_at=now, version=self.version + 1)

    def recommit(self, committed_by: Any, now: datetime) -> Commitment:
        """Reuse a withdrawn row; committing an active one again changes nothing."""
        if self.active:
            return self
        return replace(
            self,
            committed_by=_required("committed_by", committed_by),
            committed_at=now,
            withdrawn_at=None,
            miss_cause=None,
            cause_recorded_by=None,
            cause_recorded_at=None,
            version=self.version + 1,
        )

    def fulfilled_by(self, task: Task) -> bool:
        """Finished in that week or before it."""
        return task.completed_on is not None and task.completed_on <= week_end(self.week_start)

    def record_cause(
        self,
        cause: Any,
        *,
        by: Any,
        now: datetime,
        today: date,
        task: Task | None = None,
    ) -> Commitment:
        if not self.active:
            raise CommitmentNotActive(self.week_start)
        if not can_record_cause(self.week_start, today):
            raise MissCauseTooEarly(self.week_start)
        if task is not None and self.fulfilled_by(task):
            raise CommitmentAlreadyFulfilled()
        text = _required("cause", cause, CAUSE_LIMIT)
        return replace(
            self,
            miss_cause=text,
            cause_recorded_by=_required("cause_recorded_by", by),
            cause_recorded_at=now,
            version=self.version + 1,
        )

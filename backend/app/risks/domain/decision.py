"""Approved decisions of a project (RGB-39): what was decided, who took it and when.

A decision is immutable: it is never edited nor deleted, only superseded by recording another
that replaces it. Each decision is superseded at most once (the new one may be superseded in
turn). Named `DecisionRecord` so as not to clash with `access.domain.policy.Decision`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Any

from backend.app.risks.domain.errors import DecisionAlreadySuperseded, InvalidField
from backend.app.risks.domain.risk import parse_date, required_text

SUMMARY_LIMIT = 2000
DECIDED_BY_LIMIT = 200


@dataclass(frozen=True)
class DecisionRecord:
    id: str
    project_id: str
    summary: str
    decided_by: str
    decided_on: date
    recorded_by: str
    supersedes: str | None
    superseded_by: str | None

    @classmethod
    def record(
        cls,
        *,
        project_id: str,
        summary: Any,
        decided_by: Any,
        decided_on: Any,
        recorded_by: str,
        today: date,
        replaces: DecisionRecord | None = None,
    ) -> DecisionRecord:
        """Validate a new decision (the database assigns the id). `replaces` is the decision it
        supersedes, which must not have been superseded already."""
        what = required_text("summary", summary, SUMMARY_LIMIT)
        who = required_text("decided_by", decided_by, DECIDED_BY_LIMIT)
        when = parse_date("decided_on", decided_on)
        if when > today:
            raise InvalidField("decided_on", "no puede ser una fecha futura")
        record = cls(
            id="",
            project_id=project_id,
            summary=what,
            decided_by=who,
            decided_on=when,
            recorded_by=recorded_by,
            supersedes=None if replaces is None else replaces.id,
            superseded_by=None,
        )
        if replaces is not None and replaces.superseded_by is not None:
            raise DecisionAlreadySuperseded(replaces.id)
        return record

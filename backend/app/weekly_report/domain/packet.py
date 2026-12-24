"""The minimal packet that leaves towards the model (RGB-42). Pure rules, no I/O.

`ProjectFacts` has no field for a name, a client, a person or any free text, so none can leave.
A datum the platform does not have is `None` here and travels as «no disponible»: never as null,
never omitted. The server adds the names when it returns the report.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Any

NOT_AVAILABLE = "no disponible"
NOT_APPLICABLE = "no aplica"
LAST_PHASE = 7

# A code is an identifier. Anything that could carry a sentence is refused.
_CODE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,39}")
_RISKY_LIGHTS = frozenset({"amber", "red"})
_READY = "ready"


class InvalidPacket(ValueError):
    """The packet cannot be sent: a project code is not a plain identifier or is repeated."""


class Section(str, Enum):
    """The sections the model writes, in reading order."""

    AT_RISK = "at_risk"
    UPCOMING_PROMOTIONS = "upcoming_promotions"
    BLOCKERS = "blockers"
    PAUSES = "pauses"


@dataclass(frozen=True)
class Promotion:
    state: str  # ready, in_progress or blocked
    next_phase: int
    missing: tuple[str, ...]  # catalogue labels only


@dataclass(frozen=True)
class ProjectFacts:
    """What is known of a started project; `None` is a datum that is not available."""

    code: str
    phase: int
    phase_name: str
    traffic_light: str | None
    delay_weeks: Decimal | None
    paused: bool
    expected_resumption: date | None
    promotion: Promotion | None
    open_high_risks: int
    open_issues: int
    next_milestone_on: date | None
    missed_commitments: int

    @property
    def has_next_phase(self) -> bool:
        return self.phase < LAST_PHASE

    def sections(self) -> tuple[Section, ...]:
        """The sections the data put this project in; most projects are in none."""
        belongs = {
            Section.AT_RISK: self.traffic_light in _RISKY_LIGHTS
            or (self.delay_weeks or 0) > 0
            or self.open_high_risks > 0,
            Section.UPCOMING_PROMOTIONS: self.promotion is not None
            and self.promotion.state == _READY,
            Section.BLOCKERS: self.open_issues > 0 or self.missed_commitments > 0,
            Section.PAUSES: self.paused,
        }
        return tuple(section for section in Section if belongs[section])

    def unavailable(self) -> tuple[str, ...]:
        """Spanish labels of the data that are missing (not of those that do not apply)."""
        absent = (
            ("semáforo", self.traffic_light is None),
            ("semanas de retraso", self.delay_weeks is None),
            ("fecha de reanudación", self.paused and self.expected_resumption is None),
            ("estado de la promoción", self.has_next_phase and self.promotion is None),
            ("fecha del próximo hito", self.next_milestone_on is None),
        )
        return tuple(label for label, missing in absent if missing)

    def to_payload(self, as_of: date) -> dict[str, Any]:
        delay = NOT_AVAILABLE if self.delay_weeks is None else float(self.delay_weeks)
        return {
            "code": self.code,
            "phase": self.phase,
            "phase_name": self.phase_name,
            "traffic_light": self.traffic_light or NOT_AVAILABLE,
            "delay_weeks": delay,
            "pause": self._pause(as_of),
            "promotion": self._promotion(),
            "open_high_risks": self.open_high_risks,
            "open_issues": self.open_issues,
            "next_milestone_on": _day(self.next_milestone_on),
            "missed_commitments": self.missed_commitments,
            "sections": [section.value for section in self.sections()],
        }

    def _pause(self, as_of: date) -> dict[str, Any]:
        if not self.paused:
            return {
                "paused": False,
                "expected_resumption": NOT_APPLICABLE,
                "overdue": NOT_APPLICABLE,
            }
        due = self.expected_resumption
        return {
            "paused": True,
            "expected_resumption": _day(due),
            "overdue": NOT_AVAILABLE if due is None else due < as_of,
        }

    def _promotion(self) -> dict[str, Any] | str:
        if not self.has_next_phase:
            return NOT_APPLICABLE
        if self.promotion is None:
            return NOT_AVAILABLE
        return {
            "state": self.promotion.state,
            "next_phase": self.promotion.next_phase,
            "missing": list(self.promotion.missing),
        }


def _day(day: date | None) -> str:
    return NOT_AVAILABLE if day is None else day.isoformat()


@dataclass(frozen=True)
class Packet:
    week_start: date
    as_of: date
    projects: tuple[ProjectFacts, ...]

    def __post_init__(self) -> None:
        codes = [project.code for project in self.projects]
        if not all(_CODE.fullmatch(code) for code in codes) or len(set(codes)) != len(codes):
            raise InvalidPacket("project codes must be unique plain identifiers")

    def find(self, code: str) -> ProjectFacts | None:
        return next((project for project in self.projects if project.code == code), None)

    def totals(self) -> dict[str, int]:
        """Numbers of projects: the only figures the summary may use."""
        return {
            "projects": len(self.projects),
            **{s.value: sum(s in p.sections() for p in self.projects) for s in Section},
            "with_unavailable_data": sum(bool(p.unavailable()) for p in self.projects),
        }

    def to_payload(self) -> dict[str, Any]:
        return {
            "week_start": self.week_start.isoformat(),
            "as_of": self.as_of.isoformat(),
            "totals": self.totals(),
            "projects": [project.to_payload(self.as_of) for project in self.projects],
        }

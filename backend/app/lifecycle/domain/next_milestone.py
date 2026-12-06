"""Next milestone of a project (RGB-11): what comes next and when. Project data, not a state.

A past date is accepted on purpose: the milestone is simply overdue, and the portfolio does not
count it among the milestones of the next seven days.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any

from backend.app.lifecycle.domain.errors import InvalidMilestoneField, RequiredMilestoneField
from backend.app.shared.text import is_storable

MAX_NAME_LENGTH = 200
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


@dataclass(frozen=True)
class NextMilestone:
    name: str
    due_on: date

    @classmethod
    def from_input(cls, name: Any, due_on: Any) -> NextMilestone:
        """Validates the name first, then the date: the first error wins."""
        return cls(_name(name), _due_on(due_on))


def _blank(value: Any) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _name(value: Any) -> str:
    if _blank(value):
        raise RequiredMilestoneField("name")
    if not isinstance(value, str):
        raise InvalidMilestoneField("name", "debe ser un texto")
    text = value.strip()
    if not is_storable(text):
        raise InvalidMilestoneField("name", "contiene caracteres no permitidos")
    if len(text) > MAX_NAME_LENGTH:
        raise InvalidMilestoneField("name", f"admite como máximo {MAX_NAME_LENGTH} caracteres")
    return text


def _due_on(value: Any) -> date:
    if _blank(value):
        raise RequiredMilestoneField("due_on")
    if not isinstance(value, str) or not _ISO_DATE.fullmatch(value.strip()):
        raise InvalidMilestoneField("due_on", "debe ser una fecha con formato aaaa-mm-dd")
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        raise InvalidMilestoneField("due_on", "no es una fecha existente") from None

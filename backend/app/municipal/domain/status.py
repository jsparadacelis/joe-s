"""States and actions of a project's municipal procedure (RGB-37)."""

from __future__ import annotations

from enum import Enum


class MunicipalStatus(str, Enum):
    PRESENTED = "presented"
    REQUIREMENT = "requirement"
    CORRECTED = "corrected"
    GRANTED = "granted"


class RequirementStatus(str, Enum):
    OPEN = "open"
    CORRECTED = "corrected"


class MunicipalAction(str, Enum):
    REQUIRE = "require"
    CORRECT = "correct"
    TOGGLE_TASK = "toggle_task"
    GRANT = "grant"

"""Project: one phase at a time; "active" needs responsible, milestone and a calculated light."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from backend.app.lifecycle.domain.phases import validate_phase
from backend.app.timing.domain.traffic_light import TrafficLight


class IncompleteProject(ValueError):
    def __init__(self, missing: list[str]) -> None:
        self.missing = missing
        super().__init__("Para activar el proyecto falta: " + ", ".join(missing))


def activation_data_gaps(
    current_phase: int, responsible_id: str | None, next_milestone: str | None
) -> list[str]:
    """What the stored data still lacks to be «active»: the part the database CHECK reflects."""
    missing = []
    if current_phase <= 0:
        missing.append("fase iniciada")
    if not (responsible_id or "").strip():
        missing.append("responsable")
    if not (next_milestone or "").strip():
        missing.append("próximo hito")
    return missing


def activation_gaps(
    current_phase: int,
    responsible_id: str | None,
    next_milestone: str | None,
    traffic_light: TrafficLight | str | None,
) -> list[str]:
    """What the project still needs to be «active», with UI texts in Spanish.

    This is the single activation rule: the lifecycle (`Project`), the portfolio summary and the
    database CHECK `active_requires_data` must agree. Phase 0 is an opportunity (including one the
    study decided not to pursue) and can never be active. The light is the *calculated* one
    (RGB-11): having it means having a plan for the current phase.
    """
    missing = activation_data_gaps(current_phase, responsible_id, next_milestone)
    if not traffic_light:
        missing.append("semáforo")
    return missing


@dataclass(frozen=True)
class Project:
    study_id: str
    code: str
    name: str
    current_phase: int
    active: bool = False
    paused: bool = False
    responsible_id: str | None = None
    next_milestone: str | None = None
    id: str | None = None
    # Due date of the next milestone (RGB-11); activation only needs the milestone's name.
    next_milestone_on: date | None = None

    def __post_init__(self) -> None:
        for name in ("study_id", "code", "name"):
            if not getattr(self, name).strip():
                raise ValueError(f"{name} no puede estar vacío")
        validate_phase(self.current_phase)
        if self.active and (missing := self.missing_for_activation()):
            raise IncompleteProject(missing)

    def missing_for_activation(self) -> list[str]:
        # The light is calculated, not stored: the project only validates its stored data.
        return activation_data_gaps(self.current_phase, self.responsible_id, self.next_milestone)

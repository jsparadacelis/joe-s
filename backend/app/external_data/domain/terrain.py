"""Altitude of a plot (Open-Meteo, centroid only) and its slope from the IGN relief.

The slope categories are shared with the technical data (re-exported here, their historical
home); the slope itself is computed from the relief in `relief_slope.py`.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from backend.app.external_data.domain.cadastral_reference import PLOT_LENGTH
from backend.app.external_data.domain.plot import Plot, Position

# The category rule is shared with the technical data (re-exported here, its historical home).
from backend.app.shared.domain.slope import (  # noqa: F401
    SLOPE_CATEGORIES,
    STEEP_LIMIT_PCT,
    slope_category,
)

ALTITUDE_DECIMALS = 1


class InvalidTerrainData(ValueError):
    """The altitude or the slope are not usable numbers."""


@dataclass(frozen=True)
class TerrainProfile:
    """What is known about the altitude of a plot from Open-Meteo."""

    reference: str  # the 14-character plot reference
    altitude_m: float

    def __post_init__(self) -> None:
        if len(self.reference) != PLOT_LENGTH:
            raise InvalidTerrainData("A plot reference has 14 characters")
        if not math.isfinite(self.altitude_m):
            raise InvalidTerrainData("The altitude must be a finite number")

    def to_dict(self) -> dict[str, Any]:
        return {"altitude_m": self.altitude_m}

    @classmethod
    def from_dict(cls, reference: str, data: dict[str, Any]) -> TerrainProfile:
        """Read only the stored altitude: older payloads with `slope_pct` are accepted and the
        slope is ignored (it now comes from the relief)."""
        return cls(reference, float(data["altitude_m"]))


@dataclass(frozen=True)
class PlotSlope:
    """Mean slope of a plot from the IGN relief; `None` when it could not be measured."""

    reference: str  # the 14-character plot reference
    slope_pct: float | None

    def __post_init__(self) -> None:
        if len(self.reference) != PLOT_LENGTH:
            raise InvalidTerrainData("A plot reference has 14 characters")
        if self.slope_pct is not None and (not math.isfinite(self.slope_pct) or self.slope_pct < 0):
            raise InvalidTerrainData("The slope must be a finite, non-negative number")

    @property
    def slope_category(self) -> str | None:
        return None if self.slope_pct is None else slope_category(self.slope_pct)


def sampling_positions(plot: Plot) -> tuple[Position, ...]:
    """Where to ask for elevations: only the centroid (the altitude is the only terrain datum)."""
    return (plot.centroid,)


def profile_from_elevations(plot: Plot, elevations: Sequence[float]) -> TerrainProfile:
    """`elevations` answer `sampling_positions(plot)`, in order."""
    if len(elevations) != 1:
        raise ValueError("One elevation is needed for the centroid")
    return TerrainProfile(plot.reference, round(elevations[0], ALTITUDE_DECIMALS))

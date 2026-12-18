"""The category of a terrain slope: the options of the `slopeType` technical datum.

Shared kernel: the external data context derives it from the elevations (`TerrainProfile`) and
the technical data context derives it again when a person changes the slope (E5 · RGB-28), so
the rule lives here instead of one context importing another. `external_data.domain.terrain`
keeps its public names as re-exports.
"""

from __future__ import annotations

import math

# Exactly the options of the `slopeType` technical datum (RGB-28 catalog).
SLOPE_CATEGORIES = (
    "Llana (< 3 %)",
    "Suave (3–10 %)",
    "Moderada (10–20 %)",
    "Pronunciada (20–35 %)",
    "Muy pronunciada (> 35 %)",
)
# Lower limit (inclusive) of every category but the first; "> 35" is strict, so 35 % itself is
# still "Pronunciada" and the last category starts above its limit.
_UPPER_LIMITS_PCT = (3.0, 10.0, 20.0)
STEEP_LIMIT_PCT = 35.0


def slope_category(slope_pct: float) -> str:
    """The catalog category of a slope in %. Raises `ValueError` for a negative or non-finite
    slope."""
    if not math.isfinite(slope_pct) or slope_pct < 0:
        raise ValueError("A slope is a finite, non-negative percentage")
    for limit, category in zip(_UPPER_LIMITS_PCT, SLOPE_CATEGORIES, strict=False):
        if slope_pct < limit:
            return category
    return SLOPE_CATEGORIES[3] if slope_pct <= STEEP_LIMIT_PCT else SLOPE_CATEGORIES[4]

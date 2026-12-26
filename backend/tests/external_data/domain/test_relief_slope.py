"""The mean slope of a plot from the IGN relief, validated against the shared cases the front uses.

Each case is a fictitious relief response with an analytic expected slope (see the description of
the case in the JSON): a tilted plane, a flat surface, a non-square grid, no-data cells, a small
outline in a large window, a concave outline and no outline. The frontend runs the same file
through its own `reliefFromResponse` and `calculateReadings`.
"""

import json
from pathlib import Path

import pytest

from backend.app.external_data.domain.relief import Relief
from backend.app.external_data.domain.relief_slope import mean_slope_pct

CASES = json.loads((Path(__file__).parent / "relief_slope_cases.json").read_text())
BY_NAME = {case["name"]: case for case in CASES}


@pytest.mark.parametrize("case", CASES, ids=[case["name"] for case in CASES])
def test_the_shared_cases_give_the_analytic_slope(case):
    relief = Relief.from_dict(case["response"])

    assert mean_slope_pct(relief) == case["expected_slope_pct"]


def test_the_slope_is_rounded_to_one_decimal():
    # The tilted plane's exact gradient is sqrt(0.10² + 0.05²) = 0.111803... (11.1803 %), rounded to 11.2.
    relief = Relief.from_dict(BY_NAME["tilted_plane"]["response"])

    assert mean_slope_pct(relief) == 11.2


def test_an_outline_entirely_outside_the_window_has_no_samples():
    response = BY_NAME["tilted_plane"]["response"]
    # Same window and grid, but the outline is far to the east of the degree box.
    response = dict(response)
    response["outline"] = {
        "type": "Polygon",
        "coordinates": [
            [
                [2.0, 40.0],
                [2.001, 40.0],
                [2.001, 40.001],
                [2.0, 40.001],
                [2.0, 40.0],
            ]
        ],
    }

    assert mean_slope_pct(Relief.from_dict(response)) is None


def test_holes_of_the_outline_are_ignored():
    """The front uses the exterior ring only (as `readOutline` does); a hole does not cut samples."""
    response = BY_NAME["tilted_plane"]["response"]
    outer = response["outline"]["coordinates"][0]
    min_lon = min(p[0] for p in outer)
    max_lon = max(p[0] for p in outer)
    min_lat = min(p[1] for p in outer)
    max_lat = max(p[1] for p in outer)
    cx, cy = (min_lon + max_lon) / 2, (min_lat + max_lat) / 2
    half_x, half_y = (max_lon - min_lon) / 6, (max_lat - min_lat) / 6
    hole = [
        [cx - half_x, cy - half_y],
        [cx + half_x, cy - half_y],
        [cx + half_x, cy + half_y],
        [cx - half_x, cy + half_y],
        [cx - half_x, cy - half_y],
    ]
    response = dict(response)
    response["outline"] = {"type": "Polygon", "coordinates": [outer, hole]}

    assert mean_slope_pct(Relief.from_dict(response)) == 11.2

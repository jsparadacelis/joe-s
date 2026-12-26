"""Terrain: the altitude profile (centroid only), the relief slope and its categories.

Slope limits are 3/10/20/35 %.
"""

import math

import pytest

from backend.app.external_data.domain.terrain import (
    SLOPE_CATEGORIES,
    InvalidTerrainData,
    PlotSlope,
    TerrainProfile,
    profile_from_elevations,
    sampling_positions,
    slope_category,
)
from backend.app.technical_data.domain.catalog import definition_of
from backend.tests.external_data.domain.test_plot import REFERENCE, TRIANGLE, _plot_from_metres

# --- categories -------------------------------------------------------------------------------


def test_the_categories_are_exactly_the_options_of_the_slope_type_datum():
    assert SLOPE_CATEGORIES == definition_of("slopeType").options


@pytest.mark.parametrize(
    ("slope", "index"),
    [
        (0.0, 0),
        (2.9, 0),
        (2.99, 0),
        (3.0, 1),  # "< 3" is flat: 3 is already gentle
        (9.9, 1),
        (10.0, 2),
        (19.9, 2),
        (20.0, 3),
        (34.9, 3),
        (35.0, 3),  # "> 35" is strict: 35 is still steep
        (35.1, 4),
        (100.0, 4),
    ],
)
def test_the_category_changes_exactly_at_the_limits(slope, index):
    assert slope_category(slope) == SLOPE_CATEGORIES[index]


@pytest.mark.parametrize("bad", [-0.1, math.nan, math.inf])
def test_a_slope_that_is_not_a_percentage_has_no_category(bad):
    with pytest.raises(ValueError):
        slope_category(bad)


# --- sampling and the altitude profile --------------------------------------------------------


def test_the_only_sampling_position_is_the_centroid():
    plot = _plot_from_metres(TRIANGLE)

    assert sampling_positions(plot) == (plot.centroid,)


def test_the_profile_uses_only_the_centroid_altitude():
    plot = _plot_from_metres(TRIANGLE)

    profile = profile_from_elevations(plot, [100.04])

    assert profile == TerrainProfile(REFERENCE, 100.0)


def test_the_altitude_is_rounded_to_one_decimal():
    plot = _plot_from_metres(TRIANGLE)

    assert profile_from_elevations(plot, [100.06]).altitude_m == 100.1


@pytest.mark.parametrize("elevations", [[], [100.0, 103.0], [100.0, 103.0, 95.0]])
def test_a_wrong_number_of_elevations_is_rejected(elevations):
    with pytest.raises(ValueError):
        profile_from_elevations(_plot_from_metres(TRIANGLE), elevations)


# --- the slope --------------------------------------------------------------------------------


def test_a_plot_slope_derives_its_category_from_its_value():
    assert PlotSlope(REFERENCE, 4.2).slope_category == "Suave (3–10 %)"


def test_a_plot_slope_without_a_value_has_no_category():
    assert PlotSlope(REFERENCE, None).slope_category is None


@pytest.mark.parametrize(
    "args",
    [
        ("SHORT", 1.0),
        (REFERENCE, -0.1),
        (REFERENCE, math.nan),
        (REFERENCE, math.inf),
    ],
)
def test_an_invalid_plot_slope_is_rejected(args):
    with pytest.raises(InvalidTerrainData):
        PlotSlope(*args)


# --- the profile ------------------------------------------------------------------------------


def test_to_dict_has_the_altitude_only_in_english_keys():
    assert TerrainProfile(REFERENCE, 33.0).to_dict() == {"altitude_m": 33.0}


def test_from_dict_reads_the_altitude_and_ignores_a_legacy_flat_slope_payload():
    stored = {"altitude_m": 33.0, "slope_pct": 22.0, "slope_category": "stale", "x": 1}

    profile = TerrainProfile.from_dict(REFERENCE, stored)

    assert profile == TerrainProfile(REFERENCE, 33.0)
    assert profile.to_dict() == {"altitude_m": 33.0}


@pytest.mark.parametrize(
    "args",
    [
        ("SHORT", 1.0),
        (REFERENCE, math.nan),
        (REFERENCE, math.inf),
    ],
)
def test_an_invalid_profile_is_rejected(args):
    with pytest.raises(InvalidTerrainData):
        TerrainProfile(*args)

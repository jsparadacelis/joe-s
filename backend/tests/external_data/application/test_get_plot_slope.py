"""GetPlotSlope: mean slope from the IGN relief, retrying once with a 500 m window if the plot is cut."""

import json
from dataclasses import replace
from pathlib import Path
from unittest.mock import call, create_autospec

import pytest

from backend.app.external_data.application.get_plot_slope import GetPlotSlope
from backend.app.external_data.application.get_relief import GetRelief
from backend.app.external_data.domain.errors import ReliefUnavailable
from backend.app.external_data.domain.relief import Relief, ReliefOptions
from backend.app.external_data.domain.terrain import PlotSlope

CASES = json.loads(
    (Path(__file__).parent.parent / "domain" / "relief_slope_cases.json").read_text()
)
BY_NAME = {case["name"]: case for case in CASES}
REFERENCE = BY_NAME["tilted_plane"]["response"]["reference"]
RELIEF = Relief.from_dict(BY_NAME["tilted_plane"]["response"])
RAW = " 1234567dg3413s 0001ab "


@pytest.fixture
def get_relief():
    stub = create_autospec(GetRelief, spec_set=True, instance=True)
    stub.execute.return_value = RELIEF
    return stub


def test_a_normal_relief_gives_the_mean_slope_and_its_category(get_relief):
    result = GetPlotSlope(get_relief).execute(RAW)

    assert result == PlotSlope(REFERENCE, 11.2)
    assert result.slope_category == "Moderada (10–20 %)"
    get_relief.execute.assert_called_once_with(RAW, ReliefOptions(25, 300))


def test_a_plot_cut_by_the_window_is_asked_again_with_500_m(get_relief):
    cut = replace(RELIEF, parcel_clipped=True)
    get_relief.execute.side_effect = [cut, RELIEF]

    result = GetPlotSlope(get_relief).execute(RAW)

    assert result == PlotSlope(REFERENCE, 11.2)
    assert get_relief.execute.call_args_list == [
        call(RAW, ReliefOptions(25, 300)),
        call(RAW, ReliefOptions(25, 500)),
    ]


def test_a_clipped_margin_with_the_whole_plot_does_not_retry(get_relief):
    get_relief.execute.return_value = replace(RELIEF, clipped=True, parcel_clipped=False)

    result = GetPlotSlope(get_relief).execute(RAW)

    assert result.slope_pct == 11.2
    get_relief.execute.assert_called_once_with(RAW, ReliefOptions(25, 300))


def test_still_cut_at_500_m_gives_no_slope_and_no_category(get_relief):
    cut = replace(RELIEF, parcel_clipped=True)
    get_relief.execute.side_effect = [cut, cut]

    result = GetPlotSlope(get_relief).execute(RAW)

    assert result == PlotSlope(REFERENCE, None)
    assert result.slope_category is None


def test_a_failure_of_the_relief_propagates(get_relief):
    get_relief.execute.side_effect = ReliefUnavailable()

    with pytest.raises(ReliefUnavailable):
        GetPlotSlope(get_relief).execute(RAW)


def test_a_relief_without_an_outline_gives_no_slope(get_relief):
    get_relief.execute.return_value = Relief.from_dict(BY_NAME["no_outline"]["response"])

    result = GetPlotSlope(get_relief).execute(RAW)

    assert result == PlotSlope(REFERENCE, None)

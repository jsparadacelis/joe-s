"""Mean slope of a plot from the IGN relief (RGB-26 close-out).

The relief comes from `GetRelief` with the viewer defaults (margin 25 m, side 300 m) and the
same cache: a viewer request and a slope request share the entry. If the window cuts the plot,
one retry uses the largest side (500 m); if the plot still does not fit, no estimate is given
rather than measuring only part of the parcel.
"""

from __future__ import annotations

from backend.app.external_data.application.get_relief import GetRelief
from backend.app.external_data.domain.relief import ReliefOptions
from backend.app.external_data.domain.relief_slope import mean_slope_pct
from backend.app.external_data.domain.terrain import PlotSlope

DEFAULT_OPTIONS = ReliefOptions()  # margin 25 m, side 300 m (same as the viewer)
MAX_OPTIONS = ReliefOptions(max_side_m=500)


class GetPlotSlope:
    def __init__(self, get_relief: GetRelief) -> None:
        self._get_relief = get_relief

    def execute(self, raw_reference: str) -> PlotSlope:
        """Raises `InvalidCadastralReference`, `PlotNotFound`, `CadastreUnavailable`,
        `ReliefUnavailable` from the relief lookup."""
        relief = self._get_relief.execute(raw_reference, DEFAULT_OPTIONS)
        if relief.parcel_clipped:
            relief = self._get_relief.execute(raw_reference, MAX_OPTIONS)
            if relief.parcel_clipped:
                return PlotSlope(relief.reference, None)
        return PlotSlope(relief.reference, mean_slope_pct(relief))

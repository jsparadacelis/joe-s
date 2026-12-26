"""Mean slope of a plot from the IGN relief (MDT 5 m).

Exact port of the browser calculation (`frontend/lib/relief-readings.ts` and the response
translation in `frontend/lib/relief-api.ts`): the outline is projected linearly onto the metric
size of the degree box (WGS84 series at its mean latitude, not the nominal UTM window sizes),
missing cells are filled with the mean of their known orthogonal neighbours, the terrain is
sampled on a 61 x 61 grid inside the perimeter, the gradient is a central difference of 2 m and
the slope is the mean gradient magnitude in %, rounded to one decimal.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from backend.app.external_data.domain.plot import PlotGeometry, Position
from backend.app.external_data.domain.relief import Relief

DIVISIONS = 60
GRADIENT_STEP = 2
SLOPE_DECIMALS = 1


def _box_metres(
    min_lon: float, min_lat: float, max_lon: float, max_lat: float
) -> tuple[float, float]:
    """Metric size of a degree box at its mean latitude (WGS84 series for a degree's length)."""
    phi = ((min_lat + max_lat) / 2) * (math.pi / 180)
    metres_per_deg_lat = 111132.92 - 559.82 * math.cos(2 * phi) + 1.175 * math.cos(4 * phi)
    metres_per_deg_lon = 111412.84 * math.cos(phi) - 93.5 * math.cos(3 * phi)
    return (max_lon - min_lon) * metres_per_deg_lon, (max_lat - min_lat) * metres_per_deg_lat


def _ring_area(ring: Sequence[Position]) -> float:
    total = 0.0
    for index, (x0, y0) in enumerate(ring):
        x1, y1 = ring[(index + 1) % len(ring)]
        total += x0 * y1 - x1 * y0
    return abs(total) / 2


def _largest_exterior(outline: PlotGeometry | None) -> Sequence[Position] | None:
    if outline is None:
        return None
    best: Sequence[Position] | None = None
    best_area = -math.inf
    for polygon in outline.polygons:
        area = _ring_area(polygon.exterior)
        if area > best_area:
            best, best_area = polygon.exterior, area
    return best


def _fill_no_data(values: Sequence[float | None], columns: int, rows: int) -> list[float]:
    current: list[float | None] = list(values)
    while True:
        missing = [index for index, value in enumerate(current) if value is None]
        if not missing:
            return [float(value) for value in current]  # type: ignore[arg-type]
        nxt = list(current)
        for index in missing:
            row, col = divmod(index, columns)
            known: list[float] = []
            for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                r, c = row + dr, col + dc
                if r < 0 or r >= rows or c < 0 or c >= columns:
                    continue
                value = current[r * columns + c]
                if value is not None:
                    known.append(value)
            if known:
                nxt[index] = sum(known) / len(known)
        current = nxt


def _clamp(value: float, low: float, high: float) -> float:
    return min(max(value, low), high)


def _height_at(
    width: float,
    height: float,
    columns: int,
    rows: int,
    heights: Sequence[float],
    x: float,
    y: float,
) -> float:
    """Bilinear interpolation on a cell-centred grid (row 0 north), clamped to the edge."""
    u = _clamp((x / width) * columns - 0.5, 0.0, columns - 1.0)
    v = _clamp(((height - y) / height) * rows - 0.5, 0.0, rows - 1.0)
    i = min(math.floor(u), columns - 2)
    j = min(math.floor(v), rows - 2)
    fu, fv = u - i, v - j
    a = heights[j * columns + i]
    b = heights[j * columns + i + 1]
    c = heights[(j + 1) * columns + i]
    d = heights[(j + 1) * columns + i + 1]
    return (a * (1 - fu) + b * fu) * (1 - fv) + (c * (1 - fu) + d * fu) * fv


def _point_in_polygon(polygon: Sequence[Position], x: float, y: float) -> bool:
    inside = False
    j = len(polygon) - 1
    for i in range(len(polygon)):
        xi, yi = polygon[i]
        xj, yj = polygon[j]
        if (yi > y) != (yj > y) and x < ((xj - xi) * (y - yi)) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def mean_slope_pct(relief: Relief) -> float | None:
    """Mean slope in % of the plot inside the relief; `None` if there is no outline or no sample
    inside it."""
    ring = _largest_exterior(relief.outline)
    if ring is None:
        return None
    window = relief.window
    width, height = _box_metres(window.min_lon, window.min_lat, window.max_lon, window.max_lat)
    perimeter: list[Position] = [
        (
            ((lon - window.min_lon) / (window.max_lon - window.min_lon)) * width,
            ((lat - window.min_lat) / (window.max_lat - window.min_lat)) * height,
        )
        for lon, lat in ring
    ]
    if len(perimeter) > 1 and perimeter[0] == perimeter[-1]:
        perimeter = perimeter[:-1]
    columns, rows = relief.grid.ncols, relief.grid.nrows
    heights = _fill_no_data(relief.grid.values, columns, rows)

    gradient_sum = 0.0
    samples = 0
    for j in range(DIVISIONS + 1):
        y = (j * height) / DIVISIONS
        for i in range(DIVISIONS + 1):
            x = (i * width) / DIVISIONS
            if not _point_in_polygon(perimeter, x, y):
                continue
            gx = (
                _height_at(width, height, columns, rows, heights, x + GRADIENT_STEP, y)
                - _height_at(width, height, columns, rows, heights, x - GRADIENT_STEP, y)
            ) / (2 * GRADIENT_STEP)
            gy = (
                _height_at(width, height, columns, rows, heights, x, y + GRADIENT_STEP)
                - _height_at(width, height, columns, rows, heights, x, y - GRADIENT_STEP)
            ) / (2 * GRADIENT_STEP)
            gradient_sum += math.hypot(gx, gy)
            samples += 1
    if samples == 0:
        return None
    return round((gradient_sum / samples) * 100, SLOPE_DECIMALS)

"""Read the full timing of a project (RGB-23 B). Read only: nothing is written or audited."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone

from backend.app.shared.text import is_storable
from backend.app.timing.domain.errors import ProjectNotFound
from backend.app.timing.domain.ports import ProjectTimingReader
from backend.app.timing.domain.project_timing import ProjectTiming, project_timing
from backend.app.timing.domain.traffic_light import clock_day


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class GetProjectTiming:
    def __init__(
        self, reader: ProjectTimingReader, clock: Callable[[], datetime] = _utc_now
    ) -> None:
        self._reader = reader
        self._clock = clock

    def execute(self, code: str) -> ProjectTiming:
        """`ProjectNotFound` outside the study; `TimingNotAvailable` without a clock or plan.

        The day is the same `clock_day` the portfolio uses.
        """
        # A code Postgres cannot even hold (NUL, lone surrogates) names no project.
        record = self._reader.find(code) if is_storable(code) else None
        if record is None:
            raise ProjectNotFound(code)
        return project_timing(record, clock_day(self._clock()))

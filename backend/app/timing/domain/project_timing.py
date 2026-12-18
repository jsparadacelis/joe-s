"""The full timing of a project (RGB-23 B): every phase, the pause history and the totals.

Pure Python over `time_tracking`. The phases come from the successful promotions (the entry day
is `clock_day`, as in the portfolio). Each pause only counts inside the span of the phase it was
opened in: the portfolio's clock reads only the current phase's pauses, so the current phase
here always shows the same active weeks as `phase_weeks` there.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from backend.app.timing.domain.errors import TimingNotAvailable
from backend.app.timing.domain.pause import Pause
from backend.app.timing.domain.time_tracking import (
    FIRST_PLANNED_PHASE,
    InvalidSpan,
    PauseReason,
    PauseSpan,
    PhaseSpan,
    phase_spans_from_entries,
    summarize_time,
    to_weeks,
)
from backend.app.timing.domain.traffic_light import clock_day


@dataclass(frozen=True)
class TimingRecord:
    """What the timing needs to know about a project, as recorded."""

    code: str
    current_phase: int
    plan_weeks: tuple[int, ...] | None  # the confirmed baseline plan, if any
    phase_entries: tuple[tuple[int, datetime], ...]  # (phase, successful promotion into it)
    pauses: tuple[Pause, ...]


@dataclass(frozen=True)
class PhaseTiming:
    phase: int
    planned_weeks: int
    active_weeks: Decimal
    paused_weeks: Decimal


@dataclass(frozen=True)
class PauseRecord:
    """One pause of the history; `weeks` are the paused weeks it counts (until today if open)."""

    started_on: date
    resumed_on: date | None
    phase: int
    reason: PauseReason
    weeks: Decimal


@dataclass(frozen=True)
class ActivePause:
    started_on: date
    reason: PauseReason
    expected_resumption: date


@dataclass(frozen=True)
class ProjectTiming:
    code: str
    current_phase: int
    phases: tuple[PhaseTiming, ...]  # always phases 1 to 7, in order
    pauses: tuple[PauseRecord, ...]  # newest first
    active_pause: ActivePause | None
    total_active_weeks: Decimal
    total_planned_weeks: int
    total_paused_weeks: Decimal
    calendar_weeks: Decimal
    deviation_weeks: Decimal  # positive = delay


def project_timing(record: TimingRecord, as_of: date) -> ProjectTiming:
    """The timing of a started project with a plan; `TimingNotAvailable` otherwise.

    Also unavailable when the recorded dates cannot be calculated (no entry into the current
    phase, a date after `as_of`, overlapping pauses): the portfolio then shows no weeks either.
    """
    phase = record.current_phase
    if phase < FIRST_PLANNED_PHASE or record.plan_weeks is None:
        raise TimingNotAvailable(record.code)
    entries = sorted(
        (p, clock_day(at)) for p, at in record.phase_entries if FIRST_PLANNED_PHASE <= p <= phase
    )
    if phase not in {p for p, _ in entries}:
        raise TimingNotAvailable(record.code)
    spans = {span.phase: span for span in phase_spans_from_entries(entries)}
    if any(p.is_open and p.started_on > as_of for p in record.pauses):
        raise TimingNotAvailable(record.code)
    counted = [(pause, _counted_span(pause, spans, as_of)) for pause in record.pauses]
    try:
        summary = summarize_time(
            list(spans.values()),
            [span for _, span in counted if span is not None],
            plan_weeks=record.plan_weeks,
            as_of=as_of,
        )
    except (InvalidSpan, ValueError):
        raise TimingNotAvailable(record.code) from None
    if summary.current_phase != phase:
        raise TimingNotAvailable(record.code)

    return ProjectTiming(
        code=record.code,
        current_phase=phase,
        phases=tuple(
            PhaseTiming(t.phase, t.plan_weeks, t.active_weeks, t.pause_weeks)
            for t in summary.phases
        ),
        pauses=_history(counted),
        active_pause=_active_pause(record.pauses),
        total_active_weeks=summary.total_active_weeks,
        total_planned_weeks=summary.total_plan_weeks,
        total_paused_weeks=summary.total_pause_weeks,
        calendar_weeks=summary.calendar_weeks,
        deviation_weeks=summary.deviation_weeks,
    )


def _counted_span(pause: Pause, spans: dict[int, PhaseSpan], as_of: date) -> PauseSpan | None:
    """The part of the pause inside the phase it was opened in; None if nothing of it is."""
    span = spans.get(pause.phase)
    if span is None:
        return None
    start = max(pause.started_on, span.start)
    pause_end = as_of if pause.resumed_on is None else pause.resumed_on
    end = min(pause_end, as_of if span.end is None else span.end)
    if end <= start:
        return None
    return PauseSpan(start, end, pause.reason)


def _history(counted: list[tuple[Pause, PauseSpan | None]]) -> tuple[PauseRecord, ...]:
    ordered = sorted(counted, key=lambda item: item[0].started_on, reverse=True)
    return tuple(
        PauseRecord(
            started_on=pause.started_on,
            resumed_on=pause.resumed_on,
            phase=pause.phase,
            reason=pause.reason,
            weeks=to_weeks(0 if span is None else (span.end - span.start).days),
        )
        for pause, span in ordered
    )


def _active_pause(pauses: tuple[Pause, ...]) -> ActivePause | None:
    open_pause = max((p for p in pauses if p.is_open), key=lambda p: p.started_on, default=None)
    if open_pause is None:
        return None
    return ActivePause(open_pause.started_on, open_pause.reason, open_pause.expected_resumption)

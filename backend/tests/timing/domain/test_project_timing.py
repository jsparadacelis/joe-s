"""The full timing of a project (RGB-23 B): every phase, the pause history and the totals."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

import pytest

from backend.app.timing.domain.errors import TimingNotAvailable
from backend.app.timing.domain.pause import Pause
from backend.app.timing.domain.project_timing import (
    ActivePause,
    PauseRecord,
    PhaseTiming,
    TimingRecord,
    project_timing,
)
from backend.app.timing.domain.time_tracking import PauseReason, PauseSpan
from backend.app.timing.domain.traffic_light import PhaseClock, phase_consumption

TODAY = date(2026, 12, 9)
PLAN = (2, 3, 6, 8, 9, 40, 5)


def at(day: date, hour: int = 10) -> datetime:
    return datetime(day.year, day.month, day.day, hour, tzinfo=timezone.utc)


def ago(days: int) -> date:
    return TODAY - timedelta(days=days)


def a_pause(phase, start, end=None, reason=PauseReason.CLIENT_WAIT, expected=None, id_="p1"):
    return Pause(
        id=id_,
        project_id="project-1",
        phase=phase,
        reason=reason,
        started_on=start,
        expected_resumption=expected or (end or start) + timedelta(days=7),
        opened_by="demo-user",
        resumed_on=end,
        closed_by=None if end is None else "demo-user",
    )


def a_record(phase=3, entries=None, pauses=(), plan=PLAN):
    if entries is None:
        # Phase 1 entered 50 days ago, phase 2 35 days ago, phase 3 10 days ago.
        entries = ((1, at(ago(50))), (2, at(ago(35))), (3, at(ago(10))))
    return TimingRecord(
        code="PRY-2026-005",
        current_phase=phase,
        plan_weeks=plan,
        phase_entries=tuple(entries),
        pauses=tuple(pauses),
    )


class TestPhases:
    def test_always_returns_the_seven_phases_in_order(self):
        timing = project_timing(a_record(), TODAY)

        assert [p.phase for p in timing.phases] == [1, 2, 3, 4, 5, 6, 7]
        assert [p.planned_weeks for p in timing.phases] == list(PLAN)

    def test_closed_phases_count_until_the_next_entry_and_the_current_one_until_today(self):
        timing = project_timing(a_record(), TODAY)

        assert timing.phases[0] == PhaseTiming(1, 2, Decimal("2.1"), Decimal("0.0"))
        assert timing.phases[1] == PhaseTiming(2, 3, Decimal("3.6"), Decimal("0.0"))
        assert timing.phases[2] == PhaseTiming(3, 6, Decimal("1.4"), Decimal("0.0"))
        assert timing.phases[3] == PhaseTiming(4, 8, Decimal("0.0"), Decimal("0.0"))

    def test_the_current_phase_is_the_project_one(self):
        assert project_timing(a_record(), TODAY).current_phase == 3

    def test_the_entry_day_is_the_utc_day_of_the_promotion(self):
        # 23:30 at UTC-5 is already the next UTC day.
        late = datetime(2026, 12, 1, 23, 30, tzinfo=timezone(timedelta(hours=-5)))
        record = a_record(phase=1, entries=((1, late),))

        assert project_timing(record, TODAY).phases[0].active_weeks == Decimal("1.0")  # 7 days


class TestPauses:
    def test_a_closed_pause_stops_the_active_clock_of_its_phase(self):
        record = a_record(pauses=[a_pause(2, ago(30), ago(23))])

        timing = project_timing(record, TODAY)

        assert timing.phases[1] == PhaseTiming(2, 3, Decimal("2.6"), Decimal("1.0"))
        assert timing.total_paused_weeks == Decimal("1.0")

    def test_an_open_pause_stops_the_current_phase_until_today(self):
        record = a_record(pauses=[a_pause(3, ago(4), expected=ago(-3))])

        timing = project_timing(record, TODAY)

        assert timing.phases[2].active_weeks == Decimal("0.9")  # 6 active days of 10
        assert timing.phases[2].paused_weeks == Decimal("0.6")
        assert timing.active_pause == ActivePause(ago(4), PauseReason.CLIENT_WAIT, ago(-3))

    def test_without_an_open_pause_there_is_no_active_pause(self):
        record = a_record(pauses=[a_pause(2, ago(30), ago(23))])

        assert project_timing(record, TODAY).active_pause is None

    def test_the_history_goes_from_newest_to_oldest_with_the_open_one_unfinished(self):
        older = a_pause(1, ago(45), ago(43), reason=PauseReason.OTHER, id_="p1")
        closed = a_pause(2, ago(30), ago(23), id_="p2")
        open_ = a_pause(3, ago(4), reason=PauseReason.AUTHORITY_WAIT, id_="p3")

        timing = project_timing(a_record(pauses=[older, open_, closed]), TODAY)

        assert timing.pauses == (
            PauseRecord(ago(4), None, 3, PauseReason.AUTHORITY_WAIT, Decimal("0.6")),
            PauseRecord(ago(30), ago(23), 2, PauseReason.CLIENT_WAIT, Decimal("1.0")),
            PauseRecord(ago(45), ago(43), 1, PauseReason.OTHER, Decimal("0.3")),
        )

    def test_a_pause_only_counts_inside_the_phase_it_was_opened_in(self):
        # Inconsistent data: a phase 2 pause that runs past the entry into phase 3. Like the
        # portfolio, phase 3 only loses the pauses opened in phase 3.
        record = a_record(pauses=[a_pause(2, ago(14), ago(7))])

        timing = project_timing(record, TODAY)

        assert timing.phases[1].paused_weeks == Decimal("0.6")  # 4 days, until the entry
        assert timing.phases[2] == PhaseTiming(3, 6, Decimal("1.4"), Decimal("0.0"))
        assert timing.pauses[0].weeks == Decimal("0.6")

    def test_a_pause_of_a_phase_without_an_entry_counts_nothing_but_stays_in_the_history(self):
        record = a_record(entries=((3, at(ago(10))),), pauses=[a_pause(2, ago(9), ago(5))])

        timing = project_timing(record, TODAY)

        assert timing.phases[2].active_weeks == Decimal("1.4")
        assert timing.pauses == (
            PauseRecord(ago(9), ago(5), 2, PauseReason.CLIENT_WAIT, Decimal("0.0")),
        )


class TestTotals:
    def test_totals_calendar_and_deviation(self):
        record = a_record(pauses=[a_pause(2, ago(30), ago(23))])

        timing = project_timing(record, TODAY)

        # Active: 15 + 18 + 10 = 43 days; paused 7; calendar 50.
        assert timing.total_active_weeks == Decimal("6.1")
        assert timing.total_planned_weeks == sum(PLAN)
        assert timing.total_paused_weeks == Decimal("1.0")
        assert timing.calendar_weeks == Decimal("7.1")
        # Phase 1: 15 - 14 = +1; phase 2: 18 - 21 = -3; phase 3 (current) only its excess: 0.
        assert timing.deviation_weeks == Decimal("-0.3")

    def test_a_delay_is_positive(self):
        record = a_record(phase=1, entries=((1, at(ago(21))),))

        assert project_timing(record, TODAY).deviation_weeks == Decimal("1.0")


class TestNotAvailable:
    def test_an_opportunity_has_no_timing(self):
        record = a_record(phase=0, entries=())

        with pytest.raises(TimingNotAvailable):
            project_timing(record, TODAY)

    def test_a_project_without_a_confirmed_plan_has_no_timing(self):
        with pytest.raises(TimingNotAvailable):
            project_timing(a_record(plan=None), TODAY)

    def test_a_project_without_an_entry_into_its_current_phase_has_no_timing(self):
        record = a_record(entries=((1, at(ago(50))), (2, at(ago(35)))))

        with pytest.raises(TimingNotAvailable):
            project_timing(record, TODAY)

    def test_an_entry_in_the_future_has_no_timing(self):
        record = a_record(phase=1, entries=((1, at(ago(-2))),))

        with pytest.raises(TimingNotAvailable):
            project_timing(record, TODAY)

    def test_overlapping_pauses_have_no_timing(self):
        pauses = [a_pause(3, ago(8), ago(4), id_="p1"), a_pause(3, ago(6), id_="p2")]

        with pytest.raises(TimingNotAvailable):
            project_timing(a_record(pauses=pauses), TODAY)

    def test_the_error_carries_the_contract_code_and_a_spanish_message(self):
        error = TimingNotAvailable("PRY-2026-005")

        assert error.code == "timing_not_available"
        assert "plan" in str(error)


@pytest.mark.parametrize(
    "pauses",
    [
        [],
        [a_pause(3, ago(4))],
        [a_pause(3, ago(8), ago(6)), a_pause(3, ago(3))],
        [a_pause(2, ago(14), ago(7))],
        [a_pause(3, ago(15), ago(2))],  # started before the entry: clipped to it
    ],
)
def test_the_current_phase_matches_the_portfolio_clock(pauses):
    record = a_record(pauses=pauses)
    clock = PhaseClock(
        phase=3,
        entered_at=at(ago(10)),
        plan_weeks=PLAN,
        pauses=tuple(
            # What the portfolio reads: only the pauses opened in the current phase.
            PauseSpan(p.started_on, p.resumed_on, p.reason)
            for p in pauses
            if p.phase == 3
        ),
    )

    current = project_timing(record, TODAY).phases[2]
    portfolio = phase_consumption(clock, TODAY)

    assert (current.active_weeks, current.planned_weeks) == (
        portfolio.active_weeks,
        portfolio.plan_weeks,
    )

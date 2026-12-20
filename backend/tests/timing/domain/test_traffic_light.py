"""RGB-11 (slice C): the traffic light is calculated from the active weeks of the current phase.

Names fixed here for the Developer (backend/app/timing/domain/traffic_light.py, pure Python):
- TrafficLight(str, Enum): GREEN, AMBER, RED ("green", "amber", "red").
- consumption_traffic_light(active_weeks, plan_weeks: int) -> TrafficLight; `active_weeks` is any
  exact number (int, Fraction): plan <= 0 -> green; active > plan -> red; active * 5 >= plan * 4
  -> amber; otherwise green.
- clock_day(moment: datetime) -> date: the single place that turns an instant into a clock day
  (UTC).
- PhaseClock(phase, entered_at: datetime, plan_weeks: tuple[int, ...] (the 7), pauses:
  tuple[PauseSpan, ...] (those of the current phase)): frozen dataclass.
- PhaseConsumption(phase, active_days, plan_weeks) with `active_weeks` (Decimal, one decimal) and
  `traffic_light` (decided with the exact days, `Fraction(active_days, 7)`).
- phase_consumption(clock: PhaseClock | None, as_of: date) -> PhaseConsumption | None: None
  without a clock, in phase 0 or with incoherent data.
"""

from dataclasses import FrozenInstanceError
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from fractions import Fraction

import pytest

from backend.app.timing.domain.time_tracking import PauseReason, PauseSpan
from backend.app.timing.domain.traffic_light import (
    PhaseClock,
    PhaseConsumption,
    TrafficLight,
    clock_day,
    consumption_traffic_light,
    phase_consumption,
)

PLAN = (2, 3, 5, 6, 8, 36, 4)
ENTRY = datetime(2026, 10, 1, 9, 30, tzinfo=timezone.utc)
ENTRY_DAY = date(2026, 10, 1)


def a_clock(phase=3, entered_at=ENTRY, plan=PLAN, pauses=()):
    return PhaseClock(phase=phase, entered_at=entered_at, plan_weeks=plan, pauses=tuple(pauses))


def day(offset):
    """The calendar day `offset` days after the entry."""
    return ENTRY_DAY + timedelta(days=offset)


def a_pause(start, end, reason=PauseReason.CLIENT_WAIT):
    """A pause between two day offsets after the entry (`end` None: still open)."""
    return PauseSpan(day(start), None if end is None else day(end), reason)


class TestConsumptionTrafficLight:
    @pytest.mark.parametrize(
        ("active", "plan", "expected"),
        [
            (3, 5, TrafficLight.GREEN),
            (4, 5, TrafficLight.AMBER),
            (5, 5, TrafficLight.AMBER),
            (6, 5, TrafficLight.RED),
        ],
    )
    def test_thresholds_with_whole_weeks(self, active, plan, expected):
        assert consumption_traffic_light(active, plan) is expected

    @pytest.mark.parametrize("plan", [0, -1])
    def test_a_plan_without_weeks_is_green(self, plan):
        assert consumption_traffic_light(3, plan) is TrafficLight.GREEN

    def test_the_value_compares_as_text(self):
        assert TrafficLight.AMBER == "amber"

    @pytest.mark.parametrize(
        ("active", "expected"),
        [
            (Fraction(79, 100), TrafficLight.GREEN),
            (Fraction(199, 250), TrafficLight.GREEN),
            (Fraction(4, 5), TrafficLight.AMBER),
            (Fraction(1), TrafficLight.AMBER),
            (Fraction(501, 500), TrafficLight.RED),
        ],
    )
    def test_decides_with_the_exact_fraction(self, active, expected):
        assert consumption_traffic_light(active, 1) is expected


class TestExactDaysAgainstThePlan:
    """The days decide, not the one-decimal weeks that are shown (plan decision of 2026-12)."""

    @pytest.mark.parametrize(
        ("days", "expected"),
        [
            (27, TrafficLight.GREEN),
            (28, TrafficLight.AMBER),
            (35, TrafficLight.AMBER),
            (36, TrafficLight.RED),
        ],
    )
    def test_plan_of_five_weeks(self, days, expected):
        consumption = phase_consumption(a_clock(phase=3), day(days))

        assert consumption.plan_weeks == 5
        assert consumption.traffic_light is expected

    def test_plan_of_two_weeks_with_eleven_days_is_green_although_it_shows_eighty_percent(self):
        """11 days are shown as 1.6 of 2 weeks (80 %), but 11/7 is 78.6 %: still green."""
        consumption = phase_consumption(a_clock(phase=1), day(11))

        assert consumption.active_weeks == Decimal("1.6")
        assert consumption.traffic_light is TrafficLight.GREEN

    @pytest.mark.parametrize(
        ("days", "expected"),
        [
            pytest.param(12, TrafficLight.AMBER, id="twelve days is amber"),
            pytest.param(14, TrafficLight.AMBER, id="the plan itself is amber"),
            pytest.param(15, TrafficLight.RED, id="one day over is red"),
        ],
    )
    def test_plan_of_two_weeks(self, days, expected):
        assert phase_consumption(a_clock(phase=1), day(days)).traffic_light is expected


class TestPhaseConsumption:
    def test_without_a_clock_there_is_nothing_to_calculate(self):
        assert phase_consumption(None, date(2026, 10, 24)) is None

    def test_an_opportunity_has_no_consumption(self):
        assert phase_consumption(a_clock(phase=0), date(2026, 10, 24)) is None

    def test_counts_the_days_since_the_entry_into_the_phase(self):
        consumption = phase_consumption(a_clock(), date(2026, 10, 24))

        assert isinstance(consumption, PhaseConsumption)
        assert (consumption.phase, consumption.active_days, consumption.plan_weeks) == (3, 23, 5)
        assert consumption.traffic_light is TrafficLight.GREEN

    @pytest.mark.parametrize(("phase", "plan_weeks"), [(1, 2), (2, 3), (6, 36), (7, 4)])
    def test_takes_the_plan_of_the_current_phase(self, phase, plan_weeks):
        consumption = phase_consumption(a_clock(phase=phase), date(2026, 10, 24))

        assert consumption.plan_weeks == plan_weeks

    def test_entering_today_is_zero_days_and_green(self):
        consumption = phase_consumption(a_clock(), ENTRY_DAY)

        assert (consumption.active_days, consumption.active_weeks) == (0, Decimal("0.0"))
        assert consumption.traffic_light is TrafficLight.GREEN

    def test_weeks_are_rounded_to_one_decimal(self):
        assert phase_consumption(a_clock(), day(3)).active_weeks == Decimal("0.4")
        assert phase_consumption(a_clock(), day(23)).active_weeks == Decimal("3.3")
        assert phase_consumption(a_clock(), day(7)).active_weeks == Decimal("1.0")

    def test_a_late_phase_is_red_and_the_weeks_are_not_capped(self):
        consumption = phase_consumption(a_clock(phase=1), day(70))

        assert consumption.active_weeks == Decimal("10.0")
        assert consumption.traffic_light is TrafficLight.RED

    @pytest.mark.parametrize(
        "entered_at",
        [
            pytest.param(
                datetime(2026, 10, 1, 21, 30, tzinfo=timezone.utc), id="late night madrid"
            ),
            # 2026-10-01 00:30 +02:00 is 2026-10-01 22:30 UTC, still the 2nd in Madrid.
            pytest.param(
                datetime(2026, 10, 1, 0, 30, tzinfo=timezone(timedelta(hours=2))),
                id="another zone counts in madrid",
            ),
        ],
    )
    def test_the_entry_day_is_the_madrid_day_of_the_instant(self, entered_at):
        consumption = phase_consumption(a_clock(entered_at=entered_at), date(2026, 10, 2))

        assert consumption.active_days == 1

    @pytest.mark.parametrize(
        "entered_at",
        [
            pytest.param(
                datetime(2026, 10, 1, 23, 30, tzinfo=timezone.utc), id="past madrid midnight"
            ),
            pytest.param(
                datetime(2026, 10, 2, 0, 30, tzinfo=timezone(timedelta(hours=2))),
                id="same madrid day as another zone",
            ),
        ],
    )
    def test_a_late_entry_in_utc_is_already_the_next_madrid_day(self, entered_at):
        consumption = phase_consumption(a_clock(entered_at=entered_at), date(2026, 10, 2))

        assert consumption.active_days == 0


class TestPauses:
    def test_a_closed_pause_removes_its_days_from_the_active_ones(self):
        clock = a_clock(pauses=[a_pause(5, 9)])

        assert phase_consumption(clock, day(23)).active_days == 19

    def test_an_open_pause_counts_until_the_reference_date(self):
        clock = a_clock(pauses=[a_pause(10, None)])

        assert phase_consumption(clock, day(14)).active_days == 10

    def test_the_weeks_stay_frozen_while_the_project_is_paused(self):
        clock = a_clock(pauses=[a_pause(10, None)])

        early = phase_consumption(clock, day(12))
        late = phase_consumption(clock, day(60))

        assert (early.active_days, late.active_days) == (10, 10)
        assert early.active_weeks == late.active_weeks == Decimal("1.4")

    @pytest.mark.parametrize(
        ("paused_after", "expected"),
        [
            (20, TrafficLight.GREEN),
            (30, TrafficLight.AMBER),
            (36, TrafficLight.RED),
        ],
    )
    def test_the_light_is_still_calculated_with_the_frozen_weeks(self, paused_after, expected):
        clock = a_clock(pauses=[a_pause(paused_after, None)])

        assert phase_consumption(clock, day(90)).traffic_light is expected

    def test_several_pauses_add_up(self):
        clock = a_clock(pauses=[a_pause(2, 4), a_pause(10, 15), a_pause(20, None)])

        assert phase_consumption(clock, day(25)).active_days == 25 - 2 - 5 - 5

    def test_a_pause_that_started_before_the_entry_only_counts_from_the_entry(self):
        before = PauseSpan(ENTRY_DAY - timedelta(days=4), day(3), PauseReason.OTHER)

        assert phase_consumption(a_clock(pauses=[before]), day(10)).active_days == 7


class TestIncoherentData:
    """A badly recorded project must not break the whole portfolio: it is «Sin calcular»."""

    @pytest.mark.parametrize(
        ("clock", "as_of"),
        [
            pytest.param(a_clock(), date(2026, 9, 30), id="entry after the reference date"),
            pytest.param(
                a_clock(pauses=[a_pause(2, 8), a_pause(5, 10)]), day(20), id="overlapping pauses"
            ),
            pytest.param(
                a_clock(pauses=[a_pause(8, 3)]), day(20), id="pause that ends before it starts"
            ),
            *(
                pytest.param(a_clock(plan=plan), day(10), id=f"plan {plan}")
                for plan in [(2, 3, 5), (2, 3, 5, 6, 8, 36, 4, 1), (2, 3, 0, 6, 8, 36, 4)]
            ),
            pytest.param(a_clock(phase=8), day(10), id="phase that does not exist"),
        ],
    )
    def test_is_not_calculated(self, clock, as_of):
        assert phase_consumption(clock, as_of) is None


class TestPhaseClock:
    def test_is_immutable(self):
        with pytest.raises(FrozenInstanceError):
            a_clock().phase = 4


class TestClockDay:
    @pytest.mark.parametrize(
        ("moment", "expected"),
        [
            pytest.param(
                datetime(2026, 10, 24, 21, 59, tzinfo=timezone.utc), date(2026, 10, 24), id="23:59"
            ),
            pytest.param(
                datetime(2026, 10, 24, 22, 0, tzinfo=timezone.utc), date(2026, 10, 25), id="00:00"
            ),
            pytest.param(
                datetime(2026, 10, 24, 12, 0, tzinfo=timezone.utc), date(2026, 10, 24), id="noon"
            ),
            pytest.param(
                datetime(2026, 10, 25, 1, 0, tzinfo=timezone(timedelta(hours=2))),
                date(2026, 10, 25),
                id="other zones are converted to madrid",
            ),
        ],
    )
    def test_is_the_madrid_calendar_day_as_a_date_not_a_datetime(self, moment, expected):
        result = clock_day(moment)

        assert result == expected
        assert type(result) is date

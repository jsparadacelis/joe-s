"""The studio's civil calendar: Europe/Madrid, with DST and winter time."""

from datetime import date, datetime, timezone

import pytest

from backend.app.shared.clock import studio_today


@pytest.mark.parametrize(
    ("moment", "expected"),
    [
        pytest.param(
            datetime(2026, 3, 29, 23, 30, tzinfo=timezone.utc),
            date(2026, 3, 30),
            id="madrid summer time after DST starts",
        ),
        pytest.param(
            datetime(2026, 1, 15, 23, 30, tzinfo=timezone.utc),
            date(2026, 1, 16),
            id="madrid winter time past midnight",
        ),
        pytest.param(
            datetime(2026, 1, 15, 22, 59, tzinfo=timezone.utc),
            date(2026, 1, 15),
            id="madrid winter time before midnight",
        ),
    ],
)
def test_today_is_the_madrid_calendar_day_of_the_instant(moment, expected):
    assert studio_today(moment) == expected


def test_today_accepts_a_naive_datetime_as_utc():
    assert studio_today(datetime(2026, 3, 29, 23, 30)) == date(2026, 3, 30)

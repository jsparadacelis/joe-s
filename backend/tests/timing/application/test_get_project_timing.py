"""Reading a project's timing with a simulated reader."""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import create_autospec

import pytest

from backend.app.timing.application.get_project_timing import GetProjectTiming
from backend.app.timing.domain.errors import ProjectNotFound, TimingNotAvailable
from backend.app.timing.domain.ports import ProjectTimingReader
from backend.app.timing.domain.project_timing import TimingRecord

# 23:30 UTC-5 on the 8th is already the 9th in UTC and in Madrid: the clock day is Madrid's.
NOW = datetime(2026, 12, 8, 23, 30, tzinfo=timezone(timedelta(hours=-5)))
CODE = "PRY-2026-005"
PLAN = (2, 3, 6, 8, 9, 40, 5)


def a_record(phase=1, plan=PLAN):
    entered = datetime(2026, 12, 2, 9, tzinfo=timezone.utc)
    return TimingRecord(
        code=CODE,
        current_phase=phase,
        plan_weeks=plan,
        phase_entries=() if phase == 0 else ((1, entered),),
        pauses=(),
    )


@pytest.fixture
def reader():
    return create_autospec(ProjectTimingReader, spec_set=True, instance=True)


def test_reads_the_project_by_code_and_counts_until_the_madrid_clock_day(reader):
    reader.find.return_value = a_record()

    timing = GetProjectTiming(reader, clock=lambda: NOW).execute(CODE)

    reader.find.assert_called_once_with(CODE)
    assert timing.code == CODE
    assert timing.phases[0].active_weeks == Decimal("1.0")  # 2nd to 9th: 7 days


def test_an_unknown_project_is_not_found(reader):
    reader.find.return_value = None

    with pytest.raises(ProjectNotFound) as raised:
        GetProjectTiming(reader, clock=lambda: NOW).execute(CODE)

    assert raised.value.code == "project_not_found"


@pytest.mark.parametrize("code", ["PRY\x00-2026", "PRY-\udc00"])
def test_a_code_postgres_cannot_hold_is_not_found_without_reading(reader, code):
    with pytest.raises(ProjectNotFound):
        GetProjectTiming(reader, clock=lambda: NOW).execute(code)

    reader.find.assert_not_called()


@pytest.mark.parametrize("record", [a_record(phase=0), a_record(plan=None)])
def test_an_opportunity_or_a_project_without_a_plan_has_no_timing(reader, record):
    reader.find.return_value = record

    with pytest.raises(TimingNotAvailable):
        GetProjectTiming(reader, clock=lambda: NOW).execute(CODE)


def test_reading_never_writes(reader):
    reader.find.return_value = a_record()

    GetProjectTiming(reader, clock=lambda: NOW).execute(CODE)

    assert [call[0] for call in reader.method_calls] == ["find"]

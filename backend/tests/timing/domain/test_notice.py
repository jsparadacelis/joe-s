"""The overdue pause notice: when an open pause makes one, its days late and the order."""

from datetime import date

from backend.app.timing.domain.notice import (
    PAUSE_OVERDUE,
    PausedProject,
    PauseOverdueNotice,
    sort_notices,
)
from backend.app.timing.domain.pause import Pause
from backend.app.timing.domain.time_tracking import PauseReason

TODAY = date(2026, 12, 10)


def a_paused_project(expected=date(2026, 12, 1), resumed_on=None, **overrides):
    pause = Pause(
        id="pause-1",
        project_id="project-1",
        phase=3,
        reason=PauseReason.CLIENT_WAIT,
        started_on=date(2026, 11, 20),
        expected_resumption=expected,
        opened_by="user-1",
        resumed_on=resumed_on,
        closed_by=None if resumed_on is None else "user-1",
    )
    values = {
        "project_id": "project-1",
        "project_code": "PRY-T-001",
        "project_name": "House (sample)",
        "phase": 3,
        "pause": pause,
    }
    return PausedProject(**{**values, **overrides})


def a_notice(code, days):
    return PauseOverdueNotice(
        project_code=code,
        project_name="House (sample)",
        phase=3,
        reason=PauseReason.CLIENT_WAIT,
        expected_resumption=date(2026, 12, 1),
        days_overdue=days,
    )


def test_an_open_pause_past_its_date_makes_a_notice_with_the_project_and_the_days_late():
    notice = PauseOverdueNotice.of(a_paused_project(), TODAY)

    assert notice == PauseOverdueNotice(
        project_code="PRY-T-001",
        project_name="House (sample)",
        phase=3,
        reason=PauseReason.CLIENT_WAIT,
        expected_resumption=date(2026, 12, 1),
        days_overdue=9,
    )
    assert notice.kind == PAUSE_OVERDUE == "pause_overdue"


def test_a_pause_due_yesterday_is_one_day_late():
    notice = PauseOverdueNotice.of(a_paused_project(expected=date(2026, 12, 9)), TODAY)

    assert notice.days_overdue == 1


def test_a_pause_due_today_makes_no_notice():
    assert PauseOverdueNotice.of(a_paused_project(expected=TODAY), TODAY) is None


def test_a_pause_due_later_makes_no_notice():
    assert PauseOverdueNotice.of(a_paused_project(expected=date(2026, 12, 20)), TODAY) is None


def test_a_resumed_pause_makes_no_notice_even_past_its_date():
    paused = a_paused_project(resumed_on=date(2026, 12, 5))

    assert PauseOverdueNotice.of(paused, TODAY) is None


def test_the_notice_carries_the_project_phase():
    notice = PauseOverdueNotice.of(a_paused_project(phase=4), TODAY)

    assert notice.phase == 4


def test_the_most_overdue_goes_first_and_ties_go_by_project_code():
    notices = [a_notice("PRY-B", 3), a_notice("PRY-C", 9), a_notice("PRY-A", 3)]

    assert [(n.project_code, n.days_overdue) for n in sort_notices(notices)] == [
        ("PRY-C", 9),
        ("PRY-A", 3),
        ("PRY-B", 3),
    ]

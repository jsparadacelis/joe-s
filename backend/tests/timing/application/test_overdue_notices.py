"""The overdue notices use case with simulated ports: who sees each notice, days and order."""

from datetime import date, datetime, timezone
from unittest.mock import create_autospec

import pytest

from backend.app.access.domain.project_roles import ProjectRole
from backend.app.study.domain.context import RequestContext, Role
from backend.app.timing.application.overdue_notices import OverdueNotices
from backend.app.timing.domain.notice import PausedProject
from backend.app.timing.domain.pause import Pause
from backend.app.timing.domain.ports import OverduePauseReader, RoleDirectory
from backend.app.timing.domain.time_tracking import PauseReason

# Late in the UTC day: "today" is the UTC calendar day, as in the portfolio.
NOW = datetime(2026, 12, 10, 23, 30, tzinfo=timezone.utc)
TODAY = date(2026, 12, 10)

PARTNER = RequestContext("study-1", "user-1", Role.PARTNER)
DIRECTOR = RequestContext("study-1", "user-1", Role.DIRECTOR)
PROJECT_DIRECTOR = RequestContext("study-1", "user-2", Role.PROJECT_DIRECTOR)
ARCHITECT = RequestContext("study-1", "user-3", Role.ARCHITECT)


def paused(code, expected, phase=3, reason=PauseReason.CLIENT_WAIT):
    project_id = f"id-{code}"
    return PausedProject(
        project_id=project_id,
        project_code=code,
        project_name=f"{code} (sample)",
        phase=phase,
        pause=Pause(
            id=f"pause-{code}",
            project_id=project_id,
            phase=phase,
            reason=reason,
            started_on=date(2026, 11, 1),
            expected_resumption=expected,
            opened_by="user-1",
        ),
    )


def build(found, roles=None, clock=lambda: NOW):
    reader = create_autospec(OverduePauseReader, spec_set=True, instance=True)
    reader.list_overdue.return_value = found
    directory = create_autospec(RoleDirectory, spec_set=True, instance=True)
    directory.roles_by_project.return_value = roles or {}
    return OverdueNotices(reader, directory, clock=clock), reader, directory


def test_it_asks_for_the_pauses_overdue_on_the_utc_day_of_the_clock():
    madrid_midnight = datetime(2026, 12, 11, 0, 30, tzinfo=timezone.utc).astimezone()
    notices, reader, _ = build([], clock=lambda: madrid_midnight)

    notices.execute(PARTNER)

    reader.list_overdue.assert_called_once_with(date(2026, 12, 11))


def test_without_overdue_pauses_there_are_no_notices_and_no_role_read():
    notices, _, directory = build([])

    answer = notices.execute(PARTNER)

    assert answer.notices == []
    assert answer.count == 0
    directory.roles_by_project.assert_not_called()


@pytest.mark.parametrize("context", [PARTNER, DIRECTOR])
def test_management_sees_every_overdue_pause_of_the_study(context):
    notices, _, _ = build([paused("PRY-1", date(2026, 12, 1)), paused("PRY-2", date(2026, 12, 9))])

    answer = notices.execute(context)

    assert [n.project_code for n in answer.notices] == ["PRY-1", "PRY-2"]
    assert answer.count == 2


def test_each_notice_has_the_contract_data_and_the_days_late():
    notices, _, _ = build([paused("PRY-1", date(2026, 12, 1), reason=PauseReason.AUTHORITY_WAIT)])

    (notice,) = notices.execute(PARTNER).notices

    assert notice.kind == "pause_overdue"
    assert notice.project_code == "PRY-1"
    assert notice.project_name == "PRY-1 (sample)"
    assert notice.phase == 3
    assert notice.reason is PauseReason.AUTHORITY_WAIT
    assert notice.expected_resumption == date(2026, 12, 1)
    assert notice.days_overdue == 9


def test_a_project_director_sees_only_the_projects_they_direct():
    notices, _, directory = build(
        [paused("PRY-MINE", date(2026, 12, 1)), paused("PRY-OTHER", date(2026, 12, 1))],
        roles={
            "id-PRY-MINE": frozenset({ProjectRole.PROJECT_DIRECTOR}),
            "id-PRY-OTHER": frozenset({ProjectRole.ARCHITECT}),
        },
    )

    answer = notices.execute(PROJECT_DIRECTOR)

    assert [n.project_code for n in answer.notices] == ["PRY-MINE"]
    assert answer.count == 1
    directory.roles_by_project.assert_called_once_with(
        PROJECT_DIRECTOR, ["id-PRY-MINE", "id-PRY-OTHER"]
    )


def test_a_project_director_without_functions_in_the_project_sees_nothing():
    notices, _, _ = build([paused("PRY-1", date(2026, 12, 1))], roles={})

    assert notices.execute(PROJECT_DIRECTOR).count == 0


def test_an_architect_sees_nothing_even_assigned_to_the_project():
    notices, _, _ = build(
        [paused("PRY-1", date(2026, 12, 1))],
        roles={"id-PRY-1": frozenset({ProjectRole.ARCHITECT})},
    )

    answer = notices.execute(ARCHITECT)

    assert answer.notices == []
    assert answer.count == 0


def test_a_pause_the_reader_returns_that_is_not_yet_overdue_is_dropped():
    notices, _, _ = build([paused("PRY-TODAY", TODAY), paused("PRY-1", date(2026, 12, 9))])

    answer = notices.execute(PARTNER)

    assert [(n.project_code, n.days_overdue) for n in answer.notices] == [("PRY-1", 1)]


def test_the_most_overdue_goes_first_and_ties_go_by_project_code():
    notices, _, _ = build(
        [
            paused("PRY-B", date(2026, 12, 7)),
            paused("PRY-C", date(2026, 12, 1)),
            paused("PRY-A", date(2026, 12, 7)),
        ]
    )

    answer = notices.execute(PARTNER)

    assert [(n.project_code, n.days_overdue) for n in answer.notices] == [
        ("PRY-C", 9),
        ("PRY-A", 3),
        ("PRY-B", 3),
    ]

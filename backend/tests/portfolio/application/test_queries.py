"""Portfolio queries with a simulated reader."""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import create_autospec

import pytest

from backend.app.portfolio.application.queries import PortfolioQueries
from backend.app.portfolio.domain.errors import ProjectNotFound
from backend.app.portfolio.domain.ports import ProjectReader
from backend.app.portfolio.domain.project import ProjectRecord
from backend.app.timing.domain.time_tracking import PauseReason, PauseSpan
from backend.app.timing.domain.traffic_light import PhaseClock

NOW = datetime(2026, 10, 24, 15, 0, tzinfo=timezone.utc)
PLAN = (2, 3, 5, 6, 8, 36, 4)


def a_clock(phase=3, days_ago=10, pauses=(), plan=PLAN):
    """The clock of a project that entered its phase `days_ago` days before NOW (UTC)."""
    return PhaseClock(
        phase=phase,
        entered_at=NOW - timedelta(days=days_ago),
        plan_weeks=plan,
        pauses=tuple(pauses),
    )


def a_record(code="PRY-2026-001", **overrides):
    data = {
        "code": code,
        "name": "House (sample)",
        "current_phase": 0,
        "paused": False,
        "next_milestone": None,
        "responsible_id": "Owner (sample)",
        "updated_at": NOW,
        "pause_reason": None,
        "pause_expected_resumption": None,
    }
    data.update(overrides)
    return ProjectRecord(**data)


@pytest.fixture
def reader():
    return create_autospec(ProjectReader, spec_set=True, instance=True)


@pytest.fixture
def queries(reader):
    return PortfolioQueries(reader, clock=lambda: NOW)


class TestPortfolio:
    def test_as_of_is_today_in_utc(self, queries, reader):
        reader.list_projects.return_value = []

        assert queries.portfolio().as_of == date(2026, 10, 24)

    def test_entries_carry_status_days_and_owner(self, queries, reader):
        reader.list_projects.return_value = [
            a_record(updated_at=datetime(2026, 10, 21, 8, 0, tzinfo=timezone.utc))
        ]

        entry = queries.portfolio().entries[0]

        assert (entry.code, entry.phase, entry.status) == ("PRY-2026-001", 0, "no_plan")
        assert entry.owner_id == "Owner (sample)"
        assert entry.days_since_update == 3

    def test_entries_carry_whether_the_project_is_active(self, queries, reader):
        reader.list_projects.return_value = [
            a_record("PRY-2026-001", current_phase=0, next_milestone="M"),
            a_record("PRY-2026-002", current_phase=2, next_milestone="M", clock=a_clock(2)),
            a_record("PRY-2026-003", current_phase=2, next_milestone="M"),
        ]

        entries = queries.portfolio().entries

        assert [entry.active for entry in entries] == [False, True, False]

    def test_entries_are_ordered_by_code(self, queries, reader):
        reader.list_projects.return_value = [a_record("PRY-2026-002"), a_record("PRY-2026-001")]

        assert [e.code for e in queries.portfolio().entries] == ["PRY-2026-001", "PRY-2026-002"]

    def test_next_milestone_without_date(self, queries, reader):
        reader.list_projects.return_value = [a_record(next_milestone="Kick-off (sample)")]

        entry = queries.portfolio().entries[0]
        assert (entry.next_milestone, entry.next_milestone_on) == ("Kick-off (sample)", None)

    def test_next_milestone_carries_its_date(self, queries, reader):
        """RGB-11 (B): the date is the project's `next_milestone_on`."""
        reader.list_projects.return_value = [
            a_record(next_milestone="Kick-off (sample)", next_milestone_on=date(2026, 10, 30))
        ]

        assert queries.portfolio().entries[0].next_milestone_on == date(2026, 10, 30)

    def test_days_count_from_the_last_audited_event(self, queries, reader):
        reader.list_projects.return_value = [
            a_record(
                updated_at=datetime(2026, 9, 1, 8, 0, tzinfo=timezone.utc),
                last_audited_at=datetime(2026, 10, 20, 23, 0, tzinfo=timezone.utc),
            )
        ]

        assert queries.portfolio().entries[0].days_since_update == 4

    def test_without_audit_events_days_count_from_the_row_update(self, queries, reader):
        reader.list_projects.return_value = [
            a_record(updated_at=datetime(2026, 10, 14, 8, 0, tzinfo=timezone.utc))
        ]

        assert queries.portfolio().entries[0].days_since_update == 10

    def test_entries_carry_the_traffic_light_even_when_paused(self, queries, reader):
        """RGB-11 (C): the light is calculated from the clock; a paused project keeps it."""
        reader.list_projects.return_value = [
            a_record(
                "PRY-2026-001",
                current_phase=3,
                paused=True,
                # 30 active days of 35 (the plan is 5 weeks) before the pause opened: amber.
                clock=a_clock(
                    3, days_ago=60, pauses=[PauseSpan(date(2026, 9, 24), None, PauseReason.OTHER)]
                ),
            ),
            a_record("PRY-2026-002", current_phase=3, clock=a_clock(3, days_ago=40)),
            a_record("PRY-2026-003", current_phase=0),
        ]

        entries = queries.portfolio().entries

        assert [(e.status, e.traffic_light) for e in entries] == [
            ("paused", "amber"),
            ("red", "red"),
            ("no_plan", None),
        ]


class TestCalculatedTrafficLight:
    """RGB-11 (slice C): weeks and light come from the clock, with `today` in UTC."""

    def test_the_entry_carries_the_active_weeks_and_the_plan_of_the_phase(self, queries, reader):
        reader.list_projects.return_value = [a_record(current_phase=3, clock=a_clock(3, 10))]

        entry = queries.portfolio().entries[0]

        assert (entry.phase_weeks.active, entry.phase_weeks.planned) == (Decimal("1.4"), 5)
        assert (entry.status, entry.traffic_light) == ("green", "green")

    @pytest.mark.parametrize(
        ("days_ago", "light"), [(27, "green"), (28, "amber"), (35, "amber"), (36, "red")]
    )
    def test_the_light_is_decided_with_the_exact_days(self, queries, reader, days_ago, light):
        reader.list_projects.return_value = [a_record(current_phase=3, clock=a_clock(3, days_ago))]

        entry = queries.portfolio().entries[0]

        assert (entry.status, entry.traffic_light) == (light, light)

    def test_the_status_is_plain_text(self, queries, reader):
        reader.list_projects.return_value = [a_record(current_phase=3, clock=a_clock(3, 30))]

        entry = queries.portfolio().entries[0]

        assert type(entry.status) is str and type(entry.traffic_light) is str

    def test_a_paused_project_keeps_the_frozen_weeks_and_its_light(self, queries, reader):
        pause = PauseSpan(NOW.date() - timedelta(days=4), None, PauseReason.CLIENT_WAIT)
        reader.list_projects.return_value = [
            a_record(current_phase=3, paused=True, clock=a_clock(3, 30, pauses=[pause]))
        ]

        entry = queries.portfolio().entries[0]

        assert entry.status == "paused"
        assert (entry.phase_weeks.active, entry.phase_weeks.planned) == (Decimal("3.7"), 5)
        assert entry.traffic_light == "green"

    def test_an_opportunity_has_neither_weeks_nor_light(self, queries, reader):
        reader.list_projects.return_value = [a_record(current_phase=0)]

        entry = queries.portfolio().entries[0]

        assert (entry.status, entry.phase_weeks, entry.traffic_light) == ("no_plan", None, None)

    def test_a_started_project_without_a_plan_is_unknown_and_not_active(self, queries, reader):
        reader.list_projects.return_value = [
            a_record(current_phase=2, next_milestone="Review (sample)", clock=None)
        ]

        entry = queries.portfolio().entries[0]

        assert (entry.status, entry.phase_weeks, entry.traffic_light) == ("unknown", None, None)
        assert entry.active is False

    def test_incoherent_data_is_unknown_instead_of_breaking_the_portfolio(self, queries, reader):
        reader.list_projects.return_value = [
            a_record("PRY-2026-001", current_phase=3, clock=a_clock(3, days_ago=-5)),
            a_record("PRY-2026-002", current_phase=3, clock=a_clock(3, days_ago=10)),
        ]

        first, second = queries.portfolio().entries

        assert (first.status, first.phase_weeks, first.traffic_light) == ("unknown", None, None)
        assert second.status == "green"

    def test_weeks_and_light_are_null_together(self, queries, reader):
        reader.list_projects.return_value = [
            a_record("PRY-2026-001", current_phase=0),
            a_record("PRY-2026-002", current_phase=2),
            a_record("PRY-2026-003", current_phase=2, clock=a_clock(2, 3)),
        ]

        for entry in queries.portfolio().entries:
            assert (entry.phase_weeks is None) == (entry.traffic_light is None)

    def test_today_for_the_clock_is_the_utc_day_like_as_of(self, reader):
        """23:00 UTC on the 23rd is 01:00 on the 24th in Madrid: the clock still says the 23rd."""
        late = datetime(2026, 10, 23, 23, 0, tzinfo=timezone.utc)
        entered = PhaseClock(3, datetime(2026, 10, 23, 12, 0, tzinfo=timezone.utc), PLAN, ())
        reader.list_projects.return_value = [a_record(current_phase=3, clock=entered)]

        portfolio = PortfolioQueries(reader, clock=lambda: late).portfolio()

        assert portfolio.as_of == date(2026, 10, 23)
        assert portfolio.entries[0].phase_weeks.active == Decimal("0.0")

    def test_active_uses_the_calculated_light(self, queries, reader):
        reader.list_projects.return_value = [
            a_record(current_phase=3, next_milestone="Review (sample)", clock=a_clock(3, 30))
        ]

        assert queries.portfolio().entries[0].active is True

    def test_reads_every_project_with_a_single_call_to_the_port(self, queries, reader):
        reader.list_projects.return_value = [a_record(code=f"PRY-2026-00{i}") for i in range(1, 4)]

        queries.portfolio()

        reader.list_projects.assert_called_once_with()
        reader.find.assert_not_called()


class TestPause:
    def test_a_project_without_an_open_pause_has_none(self, queries, reader):
        reader.list_projects.return_value = [a_record(current_phase=2)]

        assert queries.portfolio().entries[0].pause is None

    def test_an_open_pause_carries_reason_date_and_overdue_for_today_utc(self, queries, reader):
        reader.list_projects.return_value = [
            a_record(
                current_phase=2,
                paused=True,
                pause_reason="client_wait",
                pause_expected_resumption=date(2026, 10, 20),
            )
        ]

        entry = queries.portfolio().entries[0]

        assert entry.status == "paused"
        assert (entry.pause.reason, entry.pause.expected_resumption) == (
            "client_wait",
            date(2026, 10, 20),
        )
        assert (entry.pause.overdue, entry.pause.days_overdue) == (True, 4)

    def test_a_pause_due_today_is_not_overdue(self, queries, reader):
        reader.list_projects.return_value = [
            a_record(
                current_phase=2,
                paused=True,
                pause_reason="other",
                pause_expected_resumption=date(2026, 10, 24),
            )
        ]

        pause = queries.portfolio().entries[0].pause

        assert (pause.overdue, pause.days_overdue) == (False, 0)

    def test_the_flag_alone_is_paused_without_pause_details(self, queries, reader):
        reader.list_projects.return_value = [a_record(current_phase=2, paused=True)]

        entry = queries.portfolio().entries[0]

        assert (entry.status, entry.pause) == ("paused", None)


class TestProject:
    def test_returns_code_name_and_phase(self, queries, reader):
        reader.find.return_value = a_record(current_phase=3)

        project = queries.project("PRY-2026-001")

        assert (project.code, project.name, project.current_phase) == (
            "PRY-2026-001",
            "House (sample)",
            3,
        )
        reader.find.assert_called_once_with("PRY-2026-001")

    def test_carries_the_project_type_of_the_opportunity(self, queries, reader):
        reader.find.return_value = a_record(project_type="industrial")

        assert queries.project("PRY-2026-001").project_type == "industrial"

    def test_carries_the_discard_while_it_is_still_in_force(self, queries, reader):
        reader.find.return_value = a_record(discarded=True, discard_reason="Below threshold")

        project = queries.project("PRY-2026-001")

        assert (project.discarded, project.discard_reason) == (True, "Below threshold")

    def test_an_old_discard_reason_is_not_exposed_after_the_project_moves_on(self, queries, reader):
        reader.find.return_value = a_record(
            current_phase=1, discarded=False, discard_reason="Below threshold"
        )

        project = queries.project("PRY-2026-001")

        assert (project.discarded, project.discard_reason) == (False, None)

    def test_unknown_code_is_not_found(self, queries, reader):
        reader.find.return_value = None

        with pytest.raises(ProjectNotFound) as info:
            queries.project("PRY-2026-009")

        assert info.value.code == "project_not_found"
        assert str(info.value) == "No existe el proyecto PRY-2026-009."

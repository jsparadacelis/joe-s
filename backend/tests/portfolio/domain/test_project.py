"""Portfolio status and days-since-update rules (pure domain)."""

from datetime import datetime, timedelta, timezone

import pytest

from backend.app.portfolio.domain.project import (
    ProjectRecord,
    days_since,
    is_active,
    last_update,
    status_of,
)
from backend.app.timing.domain.traffic_light import TrafficLight

NOW = datetime(2026, 10, 24, 15, 0, tzinfo=timezone.utc)


def a_record(**overrides):
    data = {
        "code": "PRY-2026-001",
        "name": "House (sample)",
        "current_phase": 2,
        "paused": False,
        "next_milestone": None,
        "responsible_id": None,
        "updated_at": NOW,
    }
    data.update(overrides)
    return ProjectRecord(**data)


class TestStatus:
    """RGB-11 (C): the light is the calculated one (a second argument), not a stored column."""

    def test_phase_zero_is_no_plan(self):
        assert status_of(a_record(current_phase=0), None) == "no_plan"

    def test_phase_zero_wins_over_pause_and_traffic_light(self):
        assert status_of(a_record(current_phase=0, paused=True), TrafficLight.RED) == "no_plan"

    def test_paused_wins_over_traffic_light(self):
        assert status_of(a_record(paused=True), TrafficLight.GREEN) == "paused"

    @pytest.mark.parametrize("light", list(TrafficLight))
    def test_traffic_light_is_the_status(self, light):
        assert status_of(a_record(), light) == light.value

    def test_the_status_is_plain_text(self):
        assert type(status_of(a_record(), TrafficLight.AMBER)) is str

    def test_a_started_project_without_a_calculated_light_is_unknown(self):
        assert status_of(a_record(), None) == "unknown"

    def test_a_paused_project_without_a_calculated_light_is_still_paused(self):
        assert status_of(a_record(paused=True), None) == "paused"


class TestIsActive:
    def test_needs_a_started_project_with_responsible_milestone_and_traffic_light(self):
        assert is_active(
            a_record(
                current_phase=2,
                responsible_id="Owner (sample)",
                next_milestone="Review (sample)",
            ),
            TrafficLight.GREEN,
        )

    def test_phase_zero_is_an_opportunity_and_never_active(self):
        assert not is_active(
            a_record(
                current_phase=0,
                responsible_id="Owner (sample)",
                next_milestone="Review (sample)",
            ),
            TrafficLight.GREEN,
        )

    @pytest.mark.parametrize("light", list(TrafficLight))
    def test_any_calculated_traffic_light_counts(self, light):
        assert is_active(
            a_record(
                current_phase=2,
                responsible_id="Owner (sample)",
                next_milestone="Review (sample)",
            ),
            light,
        )

    def test_a_paused_project_remains_active_with_the_same_data(self):
        assert is_active(
            a_record(
                current_phase=2,
                paused=True,
                responsible_id="Owner (sample)",
                next_milestone="Review (sample)",
            ),
            TrafficLight.RED,
        )

    def test_without_a_calculated_traffic_light_it_is_not_active(self):
        """No plan for the current phase, nothing to calculate: the project is not active."""
        assert not is_active(
            a_record(
                current_phase=2,
                responsible_id="Owner (sample)",
                next_milestone="Review (sample)",
            ),
            None,
        )

    @pytest.mark.parametrize(
        "overrides",
        [
            {"responsible_id": None},
            {"responsible_id": ""},
            {"responsible_id": "   "},
            {"next_milestone": None},
            {"next_milestone": ""},
            {"next_milestone": "   "},
        ],
    )
    def test_missing_responsible_or_milestone_is_not_active(self, overrides):
        data = {
            "current_phase": 2,
            "responsible_id": "Owner (sample)",
            "next_milestone": "Review (sample)",
        }
        data.update(overrides)

        assert not is_active(a_record(**data), TrafficLight.GREEN)


class TestRecord:
    def test_it_has_no_stored_traffic_light_and_carries_the_phase_clock(self):
        record = a_record()

        assert not hasattr(record, "traffic_light")
        assert record.clock is None


class TestDaysSince:
    def test_same_instant_is_zero(self):
        assert days_since(NOW, NOW) == 0

    def test_whole_days(self):
        assert days_since(datetime(2026, 10, 20, 23, 59, tzinfo=timezone.utc), NOW) == 3

    def test_counts_madrid_calendar_days_not_elapsed_hours(self):
        late = datetime(2026, 10, 23, 21, 59, tzinfo=timezone.utc)
        early = datetime(2026, 10, 23, 22, 1, tzinfo=timezone.utc)

        assert days_since(late, early) == 1

    def test_other_time_zones_are_converted_to_madrid(self):
        updated = datetime(2026, 10, 23, 1, 0, tzinfo=timezone(timedelta(hours=2)))

        assert days_since(updated, NOW) == 1  # 2026-10-22 23:00 UTC = 2026-10-23 01:00 Madrid

    def test_never_negative(self):
        assert days_since(datetime(2026, 10, 25, tzinfo=timezone.utc), NOW) == 0


class TestLastUpdate:
    """RGB-11 (slice A): the last update is the last successful audit event of the project."""

    def test_is_the_last_audited_event_when_there_is_one(self):
        audited = datetime(2026, 10, 22, 9, 0, tzinfo=timezone.utc)

        assert last_update(a_record(updated_at=NOW, last_audited_at=audited)) == audited

    def test_falls_back_to_the_row_update_without_audit_events(self):
        updated = datetime(2026, 10, 1, 9, 0, tzinfo=timezone.utc)

        assert last_update(a_record(updated_at=updated)) == updated

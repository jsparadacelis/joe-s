"""Portfolio status and days-since-update rules (pure domain)."""

from datetime import datetime, timedelta, timezone

import pytest

from backend.app.portfolio.domain.project import (
    ProjectRecord,
    days_since,
    is_active,
    last_update,
    status_of,
    traffic_light_of,
)

NOW = datetime(2026, 10, 24, 15, 0, tzinfo=timezone.utc)


def a_record(**overrides):
    data = {
        "code": "PRY-2026-001",
        "name": "House (sample)",
        "current_phase": 2,
        "paused": False,
        "traffic_light": None,
        "next_milestone": None,
        "responsible_id": None,
        "updated_at": NOW,
    }
    data.update(overrides)
    return ProjectRecord(**data)


class TestStatus:
    def test_phase_zero_is_no_plan(self):
        assert status_of(a_record(current_phase=0)) == "no_plan"

    def test_phase_zero_wins_over_pause_and_traffic_light(self):
        assert status_of(a_record(current_phase=0, paused=True, traffic_light="red")) == "no_plan"

    def test_paused_wins_over_traffic_light(self):
        assert status_of(a_record(paused=True, traffic_light="green")) == "paused"

    @pytest.mark.parametrize("light", ["green", "amber", "red"])
    def test_traffic_light_is_the_status(self, light):
        assert status_of(a_record(traffic_light=light)) == light

    def test_otherwise_unknown(self):
        assert status_of(a_record()) == "unknown"


class TestIsActive:
    def test_needs_a_started_project_with_responsible_milestone_and_traffic_light(self):
        assert is_active(
            a_record(
                current_phase=2,
                responsible_id="Owner (sample)",
                next_milestone="Review (sample)",
                traffic_light="green",
            )
        )

    def test_phase_zero_is_an_opportunity_and_never_active(self):
        assert not is_active(
            a_record(
                current_phase=0,
                responsible_id="Owner (sample)",
                next_milestone="Review (sample)",
                traffic_light="green",
            )
        )

    @pytest.mark.parametrize("traffic_light", ["green", "amber", "red"])
    def test_any_stored_traffic_light_counts(self, traffic_light):
        assert is_active(
            a_record(
                current_phase=2,
                responsible_id="Owner (sample)",
                next_milestone="Review (sample)",
                traffic_light=traffic_light,
            )
        )

    def test_a_paused_project_remains_active_with_the_same_data(self):
        assert is_active(
            a_record(
                current_phase=2,
                paused=True,
                responsible_id="Owner (sample)",
                next_milestone="Review (sample)",
                traffic_light="red",
            )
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
            {"traffic_light": None},
        ],
    )
    def test_missing_responsible_milestone_or_traffic_light_is_not_active(self, overrides):
        data = {
            "current_phase": 2,
            "responsible_id": "Owner (sample)",
            "next_milestone": "Review (sample)",
            "traffic_light": "green",
        }
        data.update(overrides)

        assert not is_active(a_record(**data))


class TestDaysSince:
    def test_same_instant_is_zero(self):
        assert days_since(NOW, NOW) == 0

    def test_whole_days(self):
        assert days_since(datetime(2026, 10, 20, 23, 59, tzinfo=timezone.utc), NOW) == 4

    def test_counts_utc_calendar_days_not_elapsed_hours(self):
        late = datetime(2026, 10, 23, 23, 59, tzinfo=timezone.utc)
        early = datetime(2026, 10, 24, 0, 1, tzinfo=timezone.utc)

        assert days_since(late, early) == 1

    def test_other_time_zones_are_converted_to_utc(self):
        updated = datetime(2026, 10, 24, 1, 0, tzinfo=timezone(timedelta(hours=2)))

        assert days_since(updated, NOW) == 1  # 2026-10-23 23:00 UTC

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


class TestTrafficLight:
    """RGB-11 (slice A): the light behind «En riesgo», kept while the project is paused."""

    @pytest.mark.parametrize("light", ["green", "amber", "red"])
    def test_a_started_project_keeps_its_stored_light(self, light):
        assert traffic_light_of(a_record(traffic_light=light)) == light

    def test_a_paused_project_keeps_its_light(self):
        assert traffic_light_of(a_record(paused=True, traffic_light="red")) == "red"

    def test_an_opportunity_has_no_light(self):
        assert traffic_light_of(a_record(current_phase=0, traffic_light="amber")) is None

    @pytest.mark.parametrize("light", [None, "violet"])
    def test_without_a_known_light_there_is_none(self, light):
        assert traffic_light_of(a_record(traffic_light=light)) is None

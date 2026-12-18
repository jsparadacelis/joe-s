import dataclasses

import pytest

from backend.app.lifecycle.domain.project import (
    IncompleteProject,
    Project,
    activation_data_gaps,
    activation_gaps,
)
from backend.app.timing.domain.traffic_light import TrafficLight


def a_project(**overrides):
    values = {
        "study_id": "demo-study",
        "code": "PRY-EJ-001",
        "name": "Single-family house (sample)",
        "current_phase": 0,
    }
    return Project(**{**values, **overrides})


def an_active_project(**overrides):
    values = {
        "active": True,
        "current_phase": 2,
        "responsible_id": "demo-user",
        "next_milestone": "Briefing delivery",
    }
    return a_project(**{**values, **overrides})


class TestProject:
    def test_starts_inactive_and_not_paused(self):
        project = a_project()

        assert (project.active, project.paused) == (False, False)

    @pytest.mark.parametrize("phase", [-1, 8])
    def test_phase_must_be_between_zero_and_seven(self, phase):
        with pytest.raises(ValueError):
            a_project(current_phase=phase)

    @pytest.mark.parametrize("field", ["study_id", "code", "name"])
    def test_rejects_blank_identity_fields(self, field):
        with pytest.raises(ValueError):
            a_project(**{field: "  "})

    def test_is_immutable(self):
        project = a_project()

        with pytest.raises(dataclasses.FrozenInstanceError):
            project.current_phase = 1


class TestActive:
    def test_active_project_with_everything_is_valid(self):
        project = an_active_project()

        assert project.active is True

    @pytest.mark.parametrize(
        ("field", "label"),
        [
            ("responsible_id", "responsable"),
            ("next_milestone", "próximo hito"),
        ],
    )
    def test_active_requires_each_field_and_names_what_is_missing(self, field, label):
        with pytest.raises(IncompleteProject) as error:
            an_active_project(**{field: None})

        assert error.value.missing == [label]

    def test_lists_everything_that_is_missing(self):
        with pytest.raises(IncompleteProject) as error:
            a_project(active=True)

        assert error.value.missing == [
            "fase iniciada",
            "responsable",
            "próximo hito",
        ]

    def test_phase_zero_is_never_active_even_with_everything(self):
        """RGB-8 review: an opportunity (including «do not pursue») can never be active."""
        with pytest.raises(IncompleteProject) as error:
            an_active_project(current_phase=0)

        assert error.value.missing == ["fase iniciada"]

    def test_blank_milestone_counts_as_missing(self):
        with pytest.raises(IncompleteProject):
            an_active_project(next_milestone="  ")

    def test_inactive_project_can_be_incomplete(self):
        project = a_project(current_phase=2, responsible_id=None, next_milestone=None)

        assert project.missing_for_activation() == ["responsable", "próximo hito"]

    def test_an_active_project_is_valid_without_a_stored_traffic_light(self):
        """RGB-11 (C): the light is calculated, so the project no longer stores or requires it."""
        project = an_active_project()

        assert project.active is True
        assert not hasattr(project, "traffic_light")

    def test_a_project_cannot_be_given_a_traffic_light(self):
        with pytest.raises(TypeError):
            an_active_project(traffic_light=TrafficLight.GREEN)


class TestActivationDataGaps:
    """What the stored data lacks: the mirror of the database CHECK `active_requires_data`."""

    def test_a_started_project_with_responsible_and_milestone_lacks_nothing(self):
        assert activation_data_gaps(2, "demo-user", "Briefing delivery") == []

    def test_lists_everything_that_is_missing_in_order(self):
        assert activation_data_gaps(0, None, None) == [
            "fase iniciada",
            "responsable",
            "próximo hito",
        ]

    @pytest.mark.parametrize("blank", [None, "", "   "])
    def test_blank_responsible_and_milestone_count_as_missing(self, blank):
        assert activation_data_gaps(2, blank, "Review") == ["responsable"]
        assert activation_data_gaps(2, "demo-user", blank) == ["próximo hito"]

    def test_never_mentions_the_traffic_light(self):
        assert "semáforo" not in activation_data_gaps(0, None, None)


class TestActivationGaps:
    """The single activation rule: the stored data plus a calculated traffic light."""

    @pytest.mark.parametrize("light", [TrafficLight.GREEN, TrafficLight.RED, "amber"])
    def test_with_a_calculated_traffic_light_only_the_stored_data_can_be_missing(self, light):
        assert activation_gaps(2, "demo-user", "Review", light) == []

    def test_without_a_calculated_traffic_light_the_semaphore_is_missing(self):
        """«Has a traffic light» means «has a plan for the current phase» (calculated)."""
        assert activation_gaps(2, "demo-user", "Review", None) == ["semáforo"]

    def test_the_semaphore_comes_after_the_stored_data(self):
        assert activation_gaps(0, None, None, None) == [
            "fase iniciada",
            "responsable",
            "próximo hito",
            "semáforo",
        ]

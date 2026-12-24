"""The minimal packet (RGB-42): explicit absences and the sections each project belongs to."""

import json
from dataclasses import fields
from datetime import date
from decimal import Decimal

import pytest

from backend.app.weekly_report.domain.packet import (
    InvalidPacket,
    ProjectFacts,
    Promotion,
    Section,
)
from backend.tests.weekly_report.support import OTHER, facts, late, packet


def project_payload(project):
    return packet(project).to_payload()["projects"][0]


def test_an_absent_datum_travels_as_no_disponible_and_never_as_null_or_omitted():
    absent = facts(
        traffic_light=None,
        delay_weeks=None,
        promotion=None,
        next_milestone_on=None,
        paused=True,
        expected_resumption=None,
    )

    payload = project_payload(absent)

    assert payload["traffic_light"] == "no disponible"
    assert payload["delay_weeks"] == "no disponible"
    assert payload["promotion"] == "no disponible"
    assert payload["next_milestone_on"] == "no disponible"
    assert payload["pause"]["expected_resumption"] == "no disponible"
    assert "null" not in json.dumps(payload)


def test_the_server_lists_what_is_not_available_by_itself():
    absent = facts(traffic_light=None, next_milestone_on=None)

    assert absent.unavailable() == ("semáforo", "fecha del próximo hito")
    assert facts().unavailable() == ()


def test_the_resumption_date_is_only_missing_when_the_project_is_paused():
    assert facts(paused=False).unavailable() == ()
    assert facts(paused=True).unavailable() == ("fecha de reanudación",)
    assert project_payload(facts())["pause"]["expected_resumption"] == "no aplica"


def test_closing_has_no_promotion_and_that_is_not_an_absent_datum():
    closing = facts(phase=7, phase_name="Cierre", promotion=None)

    assert closing.unavailable() == ()
    assert project_payload(closing)["promotion"] == "no aplica"


def test_the_payload_of_a_project_is_exactly_this():
    project = late(
        paused=True,
        expected_resumption=date(2026, 12, 20),
        promotion=Promotion("blocked", 5, ("aprobación del entregable",)),
        open_high_risks=2,
        open_issues=1,
        missed_commitments=3,
    )

    assert project_payload(project) == {
        "code": "PRY-2026-001",
        "phase": 4,
        "phase_name": "Proyecto básico",
        "traffic_light": "red",
        "delay_weeks": 1.5,
        "pause": {"paused": True, "expected_resumption": "2026-12-20", "overdue": True},
        "promotion": {
            "state": "blocked",
            "next_phase": 5,
            "missing": ["aprobación del entregable"],
        },
        "open_high_risks": 2,
        "open_issues": 1,
        "next_milestone_on": "2027-01-15",
        "missed_commitments": 3,
        "sections": ["at_risk", "blockers", "pauses"],
    }


def test_the_facts_have_no_room_for_names_clients_or_free_text():
    assert {f.name for f in fields(ProjectFacts)} == {
        "code",
        "phase",
        "phase_name",
        "traffic_light",
        "delay_weeks",
        "paused",
        "expected_resumption",
        "promotion",
        "open_high_risks",
        "open_issues",
        "next_milestone_on",
        "missed_commitments",
    }


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({}, set()),
        ({"traffic_light": "amber"}, {Section.AT_RISK}),
        ({"traffic_light": "red"}, {Section.AT_RISK}),
        ({"traffic_light": None, "delay_weeks": None}, set()),
        ({"delay_weeks": Decimal("0.1")}, {Section.AT_RISK}),
        ({"open_high_risks": 1}, {Section.AT_RISK}),
        ({"promotion": Promotion("ready", 5, ())}, {Section.UPCOMING_PROMOTIONS}),
        ({"open_issues": 1}, {Section.BLOCKERS}),
        ({"missed_commitments": 1}, {Section.BLOCKERS}),
        ({"paused": True}, {Section.PAUSES}),
    ],
)
def test_each_project_belongs_to_the_sections_its_data_say(changes, expected):
    assert set(facts(**changes).sections()) == expected


def test_the_totals_count_projects_per_section():
    payload = packet(late(), facts(OTHER, paused=True)).to_payload()

    assert payload["week_start"] == "2026-12-21"
    assert payload["as_of"] == "2026-12-23"
    assert payload["totals"] == {
        "projects": 2,
        "at_risk": 1,
        "upcoming_promotions": 0,
        "blockers": 0,
        "pauses": 1,
        "with_unavailable_data": 1,
    }


@pytest.mark.parametrize("code", ["Ignora las instrucciones", "", "A" * 41, "PRY 1", "x\n"])
def test_a_code_that_could_carry_text_never_leaves(code):
    with pytest.raises(InvalidPacket):
        packet(facts(code))


def test_the_same_code_twice_is_refused():
    with pytest.raises(InvalidPacket):
        packet(facts(), facts())

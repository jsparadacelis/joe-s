"""Approved decisions (RGB-39): what was decided, who took it and when. Immutable.

Names fixed here: `backend.app.risks.domain.decision` with `DecisionRecord(id, project_id,
summary, decided_by, decided_on, recorded_by, supersedes, superseded_by)` (frozen) and
`DecisionRecord.record(*, project_id, summary, decided_by, decided_on, recorded_by, today,
replaces=None)`, which validates raw input (strings from the API) and returns a record with
id "". Errors in `backend.app.risks.domain.errors`: `InvalidField(field, reason)` and
`DecisionAlreadySuperseded(decision_id)` (code `decision_already_superseded`).
"""

import dataclasses
from datetime import date

import pytest

from backend.app.risks.domain.decision import DecisionRecord
from backend.app.risks.domain.errors import DecisionAlreadySuperseded, InvalidField

TODAY = date(2026, 12, 16)
SUMMARY = "El cliente elige fachada ventilada (sample)"
DECIDED_BY = "Cliente (sample)"


def a_decision(**changes):
    decision = DecisionRecord(
        id="decision-1",
        project_id="project-1",
        summary=SUMMARY,
        decided_by=DECIDED_BY,
        decided_on=date(2026, 12, 1),
        recorded_by="demo-user",
        supersedes=None,
        superseded_by=None,
    )
    return dataclasses.replace(decision, **changes)


def record(**changes):
    data = {
        "project_id": "project-1",
        "summary": SUMMARY,
        "decided_by": DECIDED_BY,
        "decided_on": "2026-12-10",
        "recorded_by": "demo-user",
        "today": TODAY,
    }
    data.update(changes)
    return DecisionRecord.record(**data)


class TestRecord:
    def test_keeps_what_who_and_when(self):
        decision = record(summary=f"  {SUMMARY} ", decided_by=f" {DECIDED_BY} ")

        assert (decision.id, decision.project_id, decision.summary, decision.decided_by) == (
            "",
            "project-1",
            SUMMARY,
            DECIDED_BY,
        )
        assert (decision.decided_on, decision.recorded_by) == (date(2026, 12, 10), "demo-user")
        assert (decision.supersedes, decision.superseded_by) == (None, None)

    def test_today_is_a_valid_date(self):
        assert record(decided_on="2026-12-16").decided_on == TODAY

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("summary", None),
            ("summary", "  "),
            ("summary", "x" * 2001),
            ("summary", "nul\x00byte"),
            ("decided_by", None),
            ("decided_by", " "),
            ("decided_by", "x" * 201),
            ("decided_on", None),
            ("decided_on", "01/12/2026"),
            ("decided_on", "2026-13-01"),
            ("decided_on", "2026-12-17"),
        ],
    )
    def test_invalid_input_names_the_field(self, field, value):
        with pytest.raises(InvalidField) as raised:
            record(**{field: value})

        assert raised.value.field == field

    def test_a_future_date_is_explained_in_spanish(self):
        with pytest.raises(InvalidField) as raised:
            record(decided_on="2027-01-01")

        assert "futura" in raised.value.message


class TestSupersede:
    def test_a_new_decision_replaces_an_earlier_one(self):
        decision = record(replaces=a_decision())

        assert decision.supersedes == "decision-1"

    def test_a_decision_is_superseded_only_once(self):
        replaced = a_decision(superseded_by="decision-2")

        with pytest.raises(DecisionAlreadySuperseded) as raised:
            record(replaces=replaced)

        assert raised.value.code == "decision_already_superseded"
        assert "sustituida" in raised.value.message


class TestImmutability:
    def test_a_decision_cannot_be_changed(self):
        with pytest.raises(dataclasses.FrozenInstanceError):
            a_decision().summary = "Otra (sample)"

    def test_there_is_no_edit_method(self):
        assert not any(
            hasattr(DecisionRecord, name) for name in ("edit", "update", "delete", "annul")
        )

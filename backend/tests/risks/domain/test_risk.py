"""Risks and issues (RGB-39): creation, proposals from alerts, edits and transitions.

Names fixed here: `backend.app.risks.domain.risk` with `Risk`, `RiskKind` (RISK, ISSUE),
`RiskStatus` (PROPOSED, OPEN, CLOSED, DISMISSED), `Impact` (LOW, MEDIUM, HIGH),
`RiskTransition` (ACCEPT, DISMISS, CLOSE, OCCUR), `AlertRef(code, severity, message,
suggestion)`, `RiskPermissions(can_edit, actions)`, `allowed_transitions(risk)` and
`permissions_for(risk, *, can_edit_project)`; errors in `backend.app.risks.domain.errors`
(`InvalidField(field, reason)`, `InvalidTransition(status, transition)`, `RiskLocked(status)`).

- `Risk.create(project_id=, kind=, description=, impact=, owner_id=, response=, review_on=)`
  takes raw input (strings from the API) and returns an open item, version 1, id "".
- `Risk.propose_from_alert(project_id, alert)` returns a proposed risk without owner.
- `risk.edit(changes)`, `risk.accept()`, `risk.dismiss(reason)`, `risk.close()` return a new
  `Risk` with version + 1; `risk.occur()` returns `(closed_risk, new_issue)`.
"""

from dataclasses import replace
from datetime import date

import pytest

from backend.app.risks.domain.errors import InvalidField, InvalidTransition, RiskLocked
from backend.app.risks.domain.risk import (
    AlertRef,
    Impact,
    Risk,
    RiskKind,
    RiskStatus,
    RiskTransition,
    allowed_transitions,
    permissions_for,
)

DESCRIPTION = "Retraso en la licencia municipal (sample)"
RESPONSE = "Pedir cita previa con el ayuntamiento (sample)"
OWNER = "member-1"
ALERT = AlertRef(
    code="pre_1980_building",
    severity="warning",
    message="Edificio anterior a 1980 (sample)",
    suggestion="Revisa la normativa de rehabilitación (sample)",
)


def a_risk(status=RiskStatus.OPEN, kind=RiskKind.RISK, version=1, **changes):
    risk = Risk(
        id="risk-1",
        project_id="project-1",
        kind=kind,
        status=status,
        description=DESCRIPTION,
        impact=Impact.HIGH,
        owner_id=OWNER,
        response=RESPONSE,
        review_on=date(2027, 1, 15),
        origin_alert=None,
        dismissal_reason=None,
        from_risk_id=None,
        issue_id=None,
        version=version,
    )
    return replace(risk, **changes)


def create(**changes):
    data = {
        "project_id": "project-1",
        "kind": "risk",
        "description": DESCRIPTION,
        "impact": "high",
        "owner_id": OWNER,
        "response": RESPONSE,
        "review_on": "2027-01-15",
    }
    data.update(changes)
    return Risk.create(**data)


class TestCreate:
    def test_a_new_risk_is_open_version_1_with_every_field(self):
        risk = create()

        assert (risk.id, risk.project_id, risk.kind, risk.status, risk.version) == (
            "",
            "project-1",
            RiskKind.RISK,
            RiskStatus.OPEN,
            1,
        )
        assert (risk.description, risk.impact, risk.owner_id, risk.response) == (
            DESCRIPTION,
            Impact.HIGH,
            OWNER,
            RESPONSE,
        )
        assert risk.review_on == date(2027, 1, 15)
        assert (risk.origin_alert, risk.dismissal_reason, risk.from_risk_id, risk.issue_id) == (
            None,
            None,
            None,
            None,
        )

    def test_an_issue_is_created_open_too(self):
        issue = create(kind="issue")

        assert (issue.kind, issue.status) == (RiskKind.ISSUE, RiskStatus.OPEN)

    def test_text_is_trimmed(self):
        risk = create(description=f"  {DESCRIPTION} ", response=f" {RESPONSE}  ")

        assert (risk.description, risk.response) == (DESCRIPTION, RESPONSE)

    @pytest.mark.parametrize("response", [None, "", "   "])
    def test_the_response_and_review_date_are_optional(self, response):
        risk = create(response=response, review_on=None)

        assert (risk.response, risk.review_on) == (None, None)

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("kind", "danger"),
            ("kind", None),
            ("description", None),
            ("description", "   "),
            ("description", "x" * 2001),
            ("description", "nul\x00byte"),
            ("description", 7),
            ("impact", "critical"),
            ("impact", None),
            ("owner_id", None),
            ("owner_id", "  "),
            ("owner_id", 3),
            ("response", "x" * 2001),
            ("response", 5),
            ("review_on", "15/01/2027"),
            ("review_on", "2027-02-30"),
            ("review_on", 20270115),
        ],
    )
    def test_invalid_input_names_the_field(self, field, value):
        with pytest.raises(InvalidField) as raised:
            create(**{field: value})

        assert raised.value.field == field
        assert raised.value.code == "invalid_field"

    def test_the_messages_are_in_spanish(self):
        with pytest.raises(InvalidField) as raised:
            create(description=" ")

        assert "obligatori" in raised.value.message


class TestProposeFromAlert:
    def test_an_alert_proposes_a_risk_without_owner(self):
        risk = Risk.propose_from_alert("project-1", ALERT)

        assert (risk.kind, risk.status, risk.version) == (
            RiskKind.RISK,
            RiskStatus.PROPOSED,
            1,
        )
        assert (risk.origin_alert, risk.description, risk.response) == (
            "pre_1980_building",
            ALERT.message,
            ALERT.suggestion,
        )
        assert (risk.owner_id, risk.review_on) == (None, None)

    @pytest.mark.parametrize(
        ("severity", "impact"), [("warning", Impact.MEDIUM), ("info", Impact.LOW)]
    )
    def test_the_impact_follows_the_severity(self, severity, impact):
        risk = Risk.propose_from_alert("project-1", replace(ALERT, severity=severity))

        assert risk.impact is impact

    def test_a_proposal_is_never_open(self):
        """Neither the system nor the AI accepts: only a person, through `accept`."""
        assert Risk.propose_from_alert("project-1", ALERT).status is not RiskStatus.OPEN


class TestEdit:
    def test_changes_the_given_fields_and_bumps_the_version(self):
        edited = a_risk().edit({"description": "Otra (sample)", "impact": "low"})

        assert (edited.description, edited.impact, edited.version) == (
            "Otra (sample)",
            Impact.LOW,
            2,
        )
        assert edited.owner_id == OWNER

    def test_none_clears_the_response_and_review_date(self):
        edited = a_risk().edit({"response": None, "review_on": None})

        assert (edited.response, edited.review_on) == (None, None)

    def test_sets_the_review_date(self):
        assert a_risk().edit({"review_on": "2027-03-01"}).review_on == date(2027, 3, 1)

    def test_a_proposed_risk_gets_its_owner(self):
        proposed = a_risk(RiskStatus.PROPOSED, owner_id=None)

        assert proposed.edit({"owner_id": OWNER}).owner_id == OWNER

    def test_an_open_item_cannot_lose_its_owner(self):
        with pytest.raises(InvalidField) as raised:
            a_risk().edit({"owner_id": None})

        assert raised.value.field == "owner_id"

    @pytest.mark.parametrize("name", ["kind", "status", "version", "origin_alert", "id"])
    def test_other_fields_cannot_be_edited(self, name):
        with pytest.raises(InvalidField) as raised:
            a_risk().edit({name: "x"})

        assert raised.value.field == name

    def test_nothing_to_change_is_refused(self):
        with pytest.raises(InvalidField) as raised:
            a_risk().edit({})

        assert raised.value.field == "fields"

    @pytest.mark.parametrize("status", [RiskStatus.CLOSED, RiskStatus.DISMISSED])
    def test_closed_and_dismissed_items_are_locked(self, status):
        with pytest.raises(RiskLocked) as raised:
            a_risk(status).edit({"description": "x"})

        assert raised.value.code == "risk_locked"


# Status and kind -> transitions it accepts.
ALLOWED = {
    (RiskKind.RISK, RiskStatus.PROPOSED): {RiskTransition.ACCEPT, RiskTransition.DISMISS},
    (RiskKind.RISK, RiskStatus.OPEN): {RiskTransition.CLOSE, RiskTransition.OCCUR},
    (RiskKind.RISK, RiskStatus.CLOSED): set(),
    (RiskKind.RISK, RiskStatus.DISMISSED): set(),
    (RiskKind.ISSUE, RiskStatus.OPEN): {RiskTransition.CLOSE},
    (RiskKind.ISSUE, RiskStatus.CLOSED): set(),
}


class TestTransitions:
    @pytest.mark.parametrize(("kind", "status"), list(ALLOWED))
    def test_allowed_transitions(self, kind, status):
        assert allowed_transitions(a_risk(status, kind)) == frozenset(ALLOWED[(kind, status)])

    def test_accept_opens_a_proposed_risk_with_owner(self):
        accepted = a_risk(RiskStatus.PROPOSED).accept()

        assert (accepted.status, accepted.version) == (RiskStatus.OPEN, 2)

    def test_accept_needs_an_owner(self):
        with pytest.raises(InvalidField) as raised:
            a_risk(RiskStatus.PROPOSED, owner_id=None).accept()

        assert raised.value.field == "owner_id"

    def test_dismiss_keeps_the_reason(self):
        dismissed = a_risk(RiskStatus.PROPOSED, owner_id=None).dismiss("  No aplica (sample) ")

        assert (dismissed.status, dismissed.dismissal_reason, dismissed.version) == (
            RiskStatus.DISMISSED,
            "No aplica (sample)",
            2,
        )

    @pytest.mark.parametrize("reason", [None, "", "   ", 4, "x" * 1001])
    def test_dismiss_needs_a_reason(self, reason):
        with pytest.raises(InvalidField) as raised:
            a_risk(RiskStatus.PROPOSED).dismiss(reason)

        assert raised.value.field == "reason"

    @pytest.mark.parametrize("kind", [RiskKind.RISK, RiskKind.ISSUE])
    def test_close_closes_an_open_item(self, kind):
        closed = a_risk(RiskStatus.OPEN, kind).close()

        assert (closed.status, closed.version) == (RiskStatus.CLOSED, 2)

    def test_occur_closes_the_risk_and_opens_a_linked_issue(self):
        risk = a_risk(version=3)

        closed, issue = risk.occur()

        assert (closed.status, closed.version, closed.kind) == (RiskStatus.CLOSED, 4, RiskKind.RISK)
        assert (issue.id, issue.kind, issue.status, issue.version) == (
            "",
            RiskKind.ISSUE,
            RiskStatus.OPEN,
            1,
        )
        assert issue.from_risk_id == "risk-1"
        assert (
            issue.project_id,
            issue.description,
            issue.impact,
            issue.owner_id,
            issue.response,
            issue.review_on,
        ) == (
            risk.project_id,
            risk.description,
            risk.impact,
            risk.owner_id,
            risk.response,
            risk.review_on,
        )

    @pytest.mark.parametrize(
        ("kind", "status", "act"),
        [
            (RiskKind.RISK, RiskStatus.OPEN, lambda r: r.accept()),
            (RiskKind.RISK, RiskStatus.OPEN, lambda r: r.dismiss("motivo")),
            (RiskKind.RISK, RiskStatus.PROPOSED, lambda r: r.close()),
            (RiskKind.RISK, RiskStatus.PROPOSED, lambda r: r.occur()),
            (RiskKind.RISK, RiskStatus.CLOSED, lambda r: r.close()),
            (RiskKind.RISK, RiskStatus.CLOSED, lambda r: r.occur()),
            (RiskKind.RISK, RiskStatus.DISMISSED, lambda r: r.accept()),
            (RiskKind.ISSUE, RiskStatus.OPEN, lambda r: r.occur()),
            (RiskKind.ISSUE, RiskStatus.CLOSED, lambda r: r.close()),
        ],
    )
    def test_any_other_transition_is_invalid(self, kind, status, act):
        with pytest.raises(InvalidTransition) as raised:
            act(a_risk(status, kind))

        assert raised.value.code == "invalid_transition"
        assert "no está permitida" in raised.value.message


class TestPermissions:
    @pytest.mark.parametrize(
        ("kind", "status", "can_edit", "actions"),
        [
            (RiskKind.RISK, RiskStatus.PROPOSED, True, ("accept", "dismiss")),
            (RiskKind.RISK, RiskStatus.OPEN, True, ("close", "occur")),
            (RiskKind.ISSUE, RiskStatus.OPEN, True, ("close",)),
            (RiskKind.RISK, RiskStatus.CLOSED, False, ()),
            (RiskKind.RISK, RiskStatus.DISMISSED, False, ()),
        ],
    )
    def test_an_editor_sees_the_transitions_of_the_status(self, kind, status, can_edit, actions):
        permissions = permissions_for(a_risk(status, kind), can_edit_project=True)

        assert (permissions.can_edit, permissions.actions) == (can_edit, actions)

    def test_without_edition_nothing_is_offered(self):
        permissions = permissions_for(a_risk(RiskStatus.PROPOSED), can_edit_project=False)

        assert (permissions.can_edit, permissions.actions) == (False, ())

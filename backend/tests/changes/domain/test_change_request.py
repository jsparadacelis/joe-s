"""ChangeRequest (RGB-38) domain rules: fields, impact, documents and lifecycle.

Pure Python, no I/O. Names fixed here:
- `backend.app.changes.domain.status`: `ChangeStatus` (proposed, analyzed, approved, rejected,
  implemented), `Transition` (analyze, approve, reject, implement) and `DecisionMedium` (email,
  meeting, signature, other), all `str` enums whose value is the API string.
- `backend.app.changes.domain.change_request`:
  - `TransitionPermission` (`EDIT_PROJECT = "edit_project"`,
    `RECORD_CHANGE_DECISION = "record_change_decision"`), `TRANSITIONS`,
    `allowed_transitions(status)` and `required_permission(transition)`;
  - `ImpactArea(applies, description)` and `Impact(scope, design, regulation, schedule,
    documentation)` with `Impact.as_dict()`;
  - `ChangeRequest` (frozen dataclass: id, project_id, origin, cause, description, impact,
    options, recommendation, decision, affected_documents, status, version, decision_date,
    decision_medium, decided_by) with `ChangeRequest.create(project_id=..., data=...)` (id ""),
    `edit(**fields)` and `transition(transition, *, actor, decision_date=None,
    decision_medium=None)`;
  - `ChangeRequestPermissions(can_edit, actions)`, `permissions_for(change, *,
    can_edit_project, can_record_decision)`, `is_web_link(text)` and `is_deliverable_id(text)`.
- `backend.app.changes.domain.errors`: `ChangeError` (base, `code`, `message`, `details()`),
  `InvalidField(field, reason)` (`invalid_field`), `InvalidTransition(status, transition)`
  (`invalid_transition`) and `ChangeRequestLocked(status)` (`change_request_locked`).

Limits: texts up to 5000 characters, at most 20 options and 20 affected documents.
"""

from dataclasses import replace
from datetime import date

import pytest

from backend.app.changes.domain.change_request import (
    ChangeRequest,
    Impact,
    ImpactArea,
    TransitionPermission,
    allowed_transitions,
    is_deliverable_id,
    is_web_link,
    permissions_for,
    required_permission,
)
from backend.app.changes.domain.errors import (
    ChangeError,
    ChangeRequestLocked,
    InvalidField,
    InvalidTransition,
)
from backend.app.changes.domain.status import ChangeStatus, DecisionMedium, Transition

PROJECT_ID = "project-1"
DELIVERABLE_ID = "33333333-3333-3333-3333-333333333333"
LINK = "https://example.test/documents/basico"
AT = date(2026, 12, 15)

DATA = {
    "origin": "Petición del promotor (sample)",
    "cause": "Cambio de la ordenanza municipal (sample)",
    "description": "Se propone girar la fachada principal (sample).",
    "impact": {
        "scope": {"applies": True, "description": "Cambia el alcance del anteproyecto (sample)."},
        "design": {"applies": True, "description": "Afecta a los planos (sample)."},
        "regulation": {"applies": False, "description": ""},
        "schedule": {"applies": False, "description": ""},
        "documentation": {"applies": True, "description": "Hay que rehacer la memoria (sample)."},
    },
    "options": ["Mantener la solución (sample)", "Girar la fachada (sample)"],
    "recommendation": "Girar la fachada (sample).",
    "decision": "",
    "affected_documents": [LINK, DELIVERABLE_ID],
}


def a_change(**changes):
    change = ChangeRequest.create(project_id=PROJECT_ID, data=DATA)
    return replace(change, **changes)


def data_with(**changes):
    return {**DATA, **changes}


def impact_with(area, **changes):
    impact = {name: dict(value) for name, value in DATA["impact"].items()}
    impact[area].update(changes)
    return impact


class TestCreate:
    def test_a_new_change_is_a_version_1_proposal(self):
        change = ChangeRequest.create(project_id=PROJECT_ID, data=DATA)

        assert (change.id, change.project_id) == ("", PROJECT_ID)
        assert (change.status, change.version) == (ChangeStatus.PROPOSED, 1)
        assert (change.decision_date, change.decision_medium, change.decided_by) == (
            None,
            None,
            None,
        )

    def test_the_texts_are_trimmed(self):
        change = ChangeRequest.create(
            project_id=PROJECT_ID, data=data_with(origin="  Petición (sample)  ")
        )

        assert change.origin == "Petición (sample)"

    def test_the_impact_keeps_the_five_areas_with_their_flag_and_description(self):
        change = ChangeRequest.create(project_id=PROJECT_ID, data=DATA)

        assert isinstance(change.impact, Impact)
        assert change.impact.scope == ImpactArea(
            True, "Cambia el alcance del anteproyecto (sample)."
        )
        assert change.impact.regulation == ImpactArea(False, "")
        assert change.impact.as_dict() == {
            "scope": {
                "applies": True,
                "description": "Cambia el alcance del anteproyecto (sample).",
            },
            "design": {"applies": True, "description": "Afecta a los planos (sample)."},
            "regulation": {"applies": False, "description": ""},
            "schedule": {"applies": False, "description": ""},
            "documentation": {
                "applies": True,
                "description": "Hay que rehacer la memoria (sample).",
            },
        }

    def test_the_options_are_trimmed_and_blank_ones_dropped(self):
        change = ChangeRequest.create(
            project_id=PROJECT_ID, data=data_with(options=["  Uno (sample) ", " ", "Dos (sample)"])
        )

        assert change.options == ("Uno (sample)", "Dos (sample)")

    def test_the_decision_starts_empty_when_it_is_not_given(self):
        change = ChangeRequest.create(
            project_id=PROJECT_ID,
            data={name: value for name, value in DATA.items() if name != "decision"},
        )

        assert change.decision == ""

    def test_affected_documents_accept_links_and_deliverable_ids(self):
        change = ChangeRequest.create(project_id=PROJECT_ID, data=DATA)

        assert change.affected_documents == (LINK, DELIVERABLE_ID)

    @pytest.mark.parametrize("field", ["origin", "cause", "description", "recommendation"])
    def test_the_required_texts_are_required(self, field):
        with pytest.raises(InvalidField) as error:
            ChangeRequest.create(project_id=PROJECT_ID, data=data_with(**{field: "  "}))

        assert error.value.field == field

    def test_a_missing_required_text_is_required(self):
        with pytest.raises(InvalidField):
            ChangeRequest.create(
                project_id=PROJECT_ID,
                data={name: value for name, value in DATA.items() if name != "cause"},
            )

    def test_a_text_longer_than_the_limit_is_refused(self):
        with pytest.raises(InvalidField) as error:
            ChangeRequest.create(project_id=PROJECT_ID, data=data_with(origin="x" * 5001))

        assert error.value.field == "origin"

    def test_the_impact_must_be_an_object_with_the_five_areas(self):
        with pytest.raises(InvalidField) as error:
            ChangeRequest.create(project_id=PROJECT_ID, data=data_with(impact=[]))

        assert error.value.field == "impact"

    def test_an_area_cannot_be_missing(self):
        impact = {name: value for name, value in DATA["impact"].items() if name != "schedule"}

        with pytest.raises(InvalidField) as error:
            ChangeRequest.create(project_id=PROJECT_ID, data=data_with(impact=impact))

        assert error.value.field == "impact"

    def test_an_unknown_area_is_refused(self):
        impact = {**DATA["impact"], "cost": {"applies": False, "description": ""}}

        with pytest.raises(InvalidField) as error:
            ChangeRequest.create(project_id=PROJECT_ID, data=data_with(impact=impact))

        assert error.value.field == "impact"

    def test_each_area_needs_a_boolean_flag_and_a_description(self):
        with pytest.raises(InvalidField) as error:
            ChangeRequest.create(
                project_id=PROJECT_ID, data=data_with(impact=impact_with("scope", applies="yes"))
            )

        assert error.value.field == "impact.scope"

    def test_a_marked_area_needs_its_description(self):
        with pytest.raises(InvalidField) as error:
            ChangeRequest.create(
                project_id=PROJECT_ID, data=data_with(impact=impact_with("design", description=" "))
            )

        assert error.value.field == "impact.design"

    def test_an_unmarked_area_may_keep_an_empty_description(self):
        change = ChangeRequest.create(
            project_id=PROJECT_ID,
            data=data_with(impact=impact_with("schedule", applies=False, description="")),
        )

        assert change.impact.schedule == ImpactArea(False, "")

    def test_the_options_must_be_a_list_of_texts(self):
        with pytest.raises(InvalidField) as error:
            ChangeRequest.create(project_id=PROJECT_ID, data=data_with(options="una sola"))

        assert error.value.field == "options"

    def test_the_options_are_limited(self):
        with pytest.raises(InvalidField):
            ChangeRequest.create(
                project_id=PROJECT_ID, data=data_with(options=[f"Opción {n}" for n in range(21)])
            )

    def test_an_affected_document_must_be_a_web_link_or_a_deliverable_id(self):
        with pytest.raises(InvalidField) as error:
            ChangeRequest.create(
                project_id=PROJECT_ID, data=data_with(affected_documents=["ftp://example.test/a"])
            )

        assert error.value.field == "affected_documents"

    def test_affected_documents_are_trimmed_and_blank_ones_dropped(self):
        change = ChangeRequest.create(
            project_id=PROJECT_ID, data=data_with(affected_documents=[f"  {LINK} ", "  "])
        )

        assert change.affected_documents == (LINK,)

    def test_affected_documents_may_be_empty(self):
        change = ChangeRequest.create(project_id=PROJECT_ID, data=data_with(affected_documents=[]))

        assert change.affected_documents == ()

    def test_affected_documents_must_be_a_list(self):
        with pytest.raises(InvalidField) as error:
            ChangeRequest.create(project_id=PROJECT_ID, data=data_with(affected_documents=LINK))

        assert error.value.field == "affected_documents"

    def test_affected_documents_are_limited(self):
        links = [f"https://example.test/documents/{n}" for n in range(21)]

        with pytest.raises(InvalidField) as error:
            ChangeRequest.create(project_id=PROJECT_ID, data=data_with(affected_documents=links))

        assert error.value.field == "affected_documents"

    def test_a_free_text_is_not_an_affected_document(self):
        with pytest.raises(InvalidField):
            ChangeRequest.create(
                project_id=PROJECT_ID, data=data_with(affected_documents=["la memoria"])
            )

    def test_a_too_long_decision_is_refused(self):
        with pytest.raises(InvalidField) as error:
            ChangeRequest.create(project_id=PROJECT_ID, data=data_with(decision="x" * 5001))

        assert error.value.field == "decision"

    def test_the_data_must_be_an_object(self):
        with pytest.raises(InvalidField) as error:
            ChangeRequest.create(project_id=PROJECT_ID, data=None)

        assert error.value.field == "fields"

    def test_invalid_field_messages_are_spanish_and_carry_the_field(self):
        with pytest.raises(InvalidField) as error:
            ChangeRequest.create(project_id=PROJECT_ID, data=data_with(cause=""))

        assert isinstance(error.value, ChangeError)
        assert error.value.code == "invalid_field"
        assert "no es válido" in error.value.message
        assert error.value.details() == {"field": "cause"}


class TestEdit:
    def test_an_editor_changes_one_field_and_keeps_the_rest(self):
        change = a_change()

        edited = change.edit(origin="  Otra causa (sample) ")

        assert edited.origin == "Otra causa (sample)"
        assert (edited.cause, edited.status, edited.version) == (
            change.cause,
            ChangeStatus.PROPOSED,
            1,
        )

    def test_the_impact_is_replaced_as_a_whole(self):
        change = a_change()
        impact = impact_with("schedule", applies=True, description="Retrasa la obra (sample).")

        edited = change.edit(impact=impact)

        assert edited.impact.schedule == ImpactArea(True, "Retrasa la obra (sample).")
        assert edited.impact.scope == change.impact.scope

    @pytest.mark.parametrize(
        ("field", "value", "expected"),
        [
            ("options", ["Tercera vía (sample)"], ("Tercera vía (sample)",)),
            ("affected_documents", [DELIVERABLE_ID], (DELIVERABLE_ID,)),
            (
                "decision",
                " Se aprueba girar la fachada (sample). ",
                "Se aprueba girar la fachada (sample).",
            ),
            ("recommendation", "Mantener (sample)", "Mantener (sample)"),
        ],
    )
    def test_every_form_field_can_be_edited(self, field, value, expected):
        edited = a_change().edit(**{field: value})

        assert getattr(edited, field) == expected

    def test_an_analyzed_change_can_still_be_edited(self):
        edited = a_change(status=ChangeStatus.ANALYZED, version=2).edit(cause="Otra (sample)")

        assert (edited.cause, edited.status, edited.version) == (
            "Otra (sample)",
            ChangeStatus.ANALYZED,
            2,
        )

    @pytest.mark.parametrize("field", ["status", "version", "decision_date", "decided_by", "id"])
    def test_the_lifecycle_fields_are_not_editable(self, field):
        with pytest.raises(InvalidField) as error:
            a_change().edit(**{field: "x"})

        assert error.value.field == field

    def test_an_edit_without_changes_is_refused(self):
        with pytest.raises(InvalidField) as error:
            a_change().edit()

        assert error.value.field == "fields"

    def test_an_unknown_field_is_refused(self):
        with pytest.raises(InvalidField) as error:
            a_change().edit(price=10)

        assert error.value.field == "price"

    @pytest.mark.parametrize(
        "status", [ChangeStatus.APPROVED, ChangeStatus.REJECTED, ChangeStatus.IMPLEMENTED]
    )
    def test_a_decided_change_is_locked(self, status):
        with pytest.raises(ChangeRequestLocked) as error:
            a_change(status=status).edit(decision="Otra decisión (sample)")

        assert error.value.status is status
        assert error.value.code == "change_request_locked"
        assert error.value.details() == {"status": status.value}

    def test_an_invalid_value_is_refused(self):
        with pytest.raises(InvalidField):
            a_change().edit(origin=" ")


class TestTransitions:
    def test_the_transition_table(self):
        assert {
            (status, transition)
            for status in ChangeStatus
            for transition in allowed_transitions(status)
        } == {
            (ChangeStatus.PROPOSED, Transition.ANALYZE),
            (ChangeStatus.ANALYZED, Transition.APPROVE),
            (ChangeStatus.ANALYZED, Transition.REJECT),
            (ChangeStatus.APPROVED, Transition.IMPLEMENT),
        }

    def test_each_transition_has_its_permission(self):
        assert {transition: required_permission(transition) for transition in Transition} == {
            Transition.ANALYZE: TransitionPermission.EDIT_PROJECT,
            Transition.APPROVE: TransitionPermission.RECORD_CHANGE_DECISION,
            Transition.REJECT: TransitionPermission.RECORD_CHANGE_DECISION,
            Transition.IMPLEMENT: TransitionPermission.EDIT_PROJECT,
        }

    def test_analyzing_moves_to_analyzed_and_counts_a_version(self):
        change = a_change().transition(Transition.ANALYZE, actor="demo-user")

        assert (change.status, change.version) == (ChangeStatus.ANALYZED, 2)
        assert change.decided_by is None

    def test_approving_records_who_when_and_how(self):
        change = a_change(status=ChangeStatus.ANALYZED, version=2).transition(
            Transition.APPROVE,
            actor="project-director",
            decision_date="2026-12-15",
            decision_medium="email",
        )

        assert (change.status, change.version) == (ChangeStatus.APPROVED, 3)
        assert (change.decision_date, change.decision_medium, change.decided_by) == (
            AT,
            DecisionMedium.EMAIL,
            "project-director",
        )

    def test_rejecting_records_who_when_and_how(self):
        change = a_change(status=ChangeStatus.ANALYZED, version=2).transition(
            Transition.REJECT,
            actor="project-director",
            decision_date="2026-12-15",
            decision_medium="meeting",
        )

        assert (change.status, change.version) == (ChangeStatus.REJECTED, 3)
        assert (change.decision_medium, change.decided_by) == (
            DecisionMedium.MEETING,
            "project-director",
        )

    @pytest.mark.parametrize("transition", [Transition.APPROVE, Transition.REJECT])
    def test_approving_and_rejecting_need_the_date(self, transition):
        with pytest.raises(InvalidField) as error:
            a_change(status=ChangeStatus.ANALYZED).transition(
                transition, actor="project-director", decision_medium="email"
            )

        assert error.value.field == "decision_date"

    @pytest.mark.parametrize("transition", [Transition.APPROVE, Transition.REJECT])
    def test_approving_and_rejecting_need_the_medium(self, transition):
        with pytest.raises(InvalidField) as error:
            a_change(status=ChangeStatus.ANALYZED).transition(
                transition, actor="project-director", decision_date="2026-12-15"
            )

        assert error.value.field == "decision_medium"

    @pytest.mark.parametrize("value", ["2026-02-30", "15/12/2026", "1999-12-15", 20261215])
    def test_the_decision_date_must_be_a_real_iso_date(self, value):
        with pytest.raises(InvalidField) as error:
            a_change(status=ChangeStatus.ANALYZED).transition(
                Transition.APPROVE,
                actor="project-director",
                decision_date=value,
                decision_medium="email",
            )

        assert error.value.field == "decision_date"

    def test_the_medium_is_one_of_the_four(self):
        with pytest.raises(InvalidField) as error:
            a_change(status=ChangeStatus.ANALYZED).transition(
                Transition.APPROVE,
                actor="project-director",
                decision_date="2026-12-15",
                decision_medium="whatsapp",
            )

        assert error.value.field == "decision_medium"

    def test_analyzing_ignores_decision_fields(self):
        change = a_change().transition(
            Transition.ANALYZE,
            actor="demo-user",
            decision_date="2026-12-15",
            decision_medium="email",
        )

        assert (change.decision_date, change.decision_medium, change.decided_by) == (
            None,
            None,
            None,
        )

    def test_a_decision_date_object_is_accepted(self):
        change = a_change(status=ChangeStatus.ANALYZED, version=2).transition(
            Transition.APPROVE,
            actor="project-director",
            decision_date=AT,
            decision_medium=DecisionMedium.OTHER,
        )

        assert (change.decision_date, change.decision_medium) == (AT, DecisionMedium.OTHER)

    def test_the_decision_date_must_be_before_2101(self):
        with pytest.raises(InvalidField) as error:
            a_change(status=ChangeStatus.ANALYZED).transition(
                Transition.REJECT,
                actor="project-director",
                decision_date="2101-01-01",
                decision_medium="email",
            )

        assert error.value.field == "decision_date"

    def test_the_transition_is_checked_before_the_decision_fields(self):
        with pytest.raises(InvalidTransition):
            a_change().transition(Transition.APPROVE, actor="project-director")

    def test_a_transition_does_not_touch_the_form(self):
        change = a_change()

        analyzed = change.transition(Transition.ANALYZE, actor="demo-user")

        assert replace(analyzed, status=change.status, version=change.version) == change

    def test_implementing_keeps_the_decision_record(self):
        approved = a_change(
            status=ChangeStatus.APPROVED,
            version=3,
            decision_date=AT,
            decision_medium=DecisionMedium.SIGNATURE,
            decided_by="project-director",
        )

        implemented = approved.transition(Transition.IMPLEMENT, actor="demo-user")

        assert (implemented.status, implemented.version) == (ChangeStatus.IMPLEMENTED, 4)
        assert implemented.decided_by == "project-director"

    @pytest.mark.parametrize(
        ("status", "transition"),
        [
            (ChangeStatus.PROPOSED, Transition.APPROVE),
            (ChangeStatus.PROPOSED, Transition.REJECT),
            (ChangeStatus.PROPOSED, Transition.IMPLEMENT),
            (ChangeStatus.ANALYZED, Transition.ANALYZE),
            (ChangeStatus.ANALYZED, Transition.IMPLEMENT),
            (ChangeStatus.APPROVED, Transition.ANALYZE),
            (ChangeStatus.APPROVED, Transition.APPROVE),
            (ChangeStatus.REJECTED, Transition.IMPLEMENT),
            (ChangeStatus.REJECTED, Transition.APPROVE),
            (ChangeStatus.IMPLEMENTED, Transition.IMPLEMENT),
        ],
    )
    def test_any_other_transition_is_refused(self, status, transition):
        with pytest.raises(InvalidTransition) as error:
            a_change(status=status).transition(
                transition,
                actor="demo-user",
                decision_date="2026-12-15",
                decision_medium="email",
            )

        assert error.value.status is status
        assert error.value.transition == transition.value
        assert error.value.code == "invalid_transition"
        assert "transición" in error.value.message

    def test_a_rejected_change_is_never_implemented(self):
        rejected = a_change(status=ChangeStatus.REJECTED, version=3)

        with pytest.raises(InvalidTransition):
            rejected.transition(Transition.IMPLEMENT, actor="demo-user")


class TestPermissions:
    def test_a_proposal_is_edited_and_analyzed_by_the_team(self):
        permissions = permissions_for(a_change(), can_edit_project=True, can_record_decision=False)

        assert permissions.can_edit is True
        assert permissions.actions == ("analyze",)

    def test_without_edition_nothing_is_possible(self):
        permissions = permissions_for(a_change(), can_edit_project=False, can_record_decision=True)

        assert permissions.can_edit is False
        assert permissions.actions == ()

    def test_only_the_decider_approves_or_rejects_an_analysis(self):
        analyzed = a_change(status=ChangeStatus.ANALYZED)

        assert (
            permissions_for(analyzed, can_edit_project=True, can_record_decision=False).actions
            == ()
        )
        assert permissions_for(
            analyzed, can_edit_project=True, can_record_decision=True
        ).actions == ("approve", "reject")
        assert permissions_for(
            analyzed, can_edit_project=False, can_record_decision=True
        ).actions == ("approve", "reject")

    def test_an_approved_change_is_implemented_but_not_edited(self):
        permissions = permissions_for(
            a_change(status=ChangeStatus.APPROVED),
            can_edit_project=True,
            can_record_decision=True,
        )

        assert permissions.can_edit is False
        assert permissions.actions == ("implement",)

    @pytest.mark.parametrize("status", [ChangeStatus.REJECTED, ChangeStatus.IMPLEMENTED])
    def test_a_closed_change_has_no_actions_and_cannot_be_edited(self, status):
        permissions = permissions_for(
            a_change(status=status), can_edit_project=True, can_record_decision=True
        )

        assert permissions.can_edit is False
        assert permissions.actions == ()


class TestDocuments:
    @pytest.mark.parametrize("link", ["https://example.test/a", "http://example.test/b?c=1"])
    def test_web_links(self, link):
        assert is_web_link(link) is True

    @pytest.mark.parametrize(
        "text", ["ftp://example.test/a", "javascript:alert(1)", "example.test/a", "https://"]
    )
    def test_not_web_links(self, text):
        assert is_web_link(text) is False

    def test_a_canonical_uuid_is_a_deliverable_id(self):
        assert is_deliverable_id(DELIVERABLE_ID) is True

    @pytest.mark.parametrize(
        "text",
        [
            "deliverable-1",
            "33333333-3333-3333-3333-33333333333Z",
            "ABCDEF00-3333-3333-3333-333333333333",
        ],
    )
    def test_other_texts_are_not_deliverable_ids(self, text):
        assert is_deliverable_id(text) is False

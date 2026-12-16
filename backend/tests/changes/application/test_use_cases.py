"""Change request use cases (RGB-38) with simulated ports: permissions, auditing and versions.

Names fixed here:
- `backend.app.changes.domain.ports`: `ChangeProject(id, code, current_phase)`,
  `ChangeRequestRepository` (`get_project(code, *, lock=False)`, `list(project_id)`,
  `get(project_id, change_request_id, *, lock=False)`, `add(project_id, change)` -> the change
  with the database id, `save(change)`) and `DeliverableDirectory`
  (`deliverable_ids(project_id) -> frozenset[str]`, the RGB-36 deliverables of the project).
- `backend.app.changes.domain.errors`: `ProjectNotFound(code)`,
  `ChangeRequestNotFound(change_request_id)` and `Forbidden(allowed)` (+ the domain errors).
- `backend.app.changes.application.authority`: `edition(context, project, roles)` and
  `deciding(context, project, roles)`, both asking `access.domain.policy` (`EDIT_PROJECT` and
  `RECORD_CHANGE_DECISION`).
- `backend.app.changes.application.view`: `ChangeRequestView(change_request, permissions)` and
  `view_for(change, *, editor, decider)`.
- `CreateChangeRequest(repository, deliverables, roles, audit_log).execute(context, code, data)`
  -> `CreateChangeRequestResult(change_request, error)`.
- `EditChangeRequest(repository, deliverables, roles, audit_log).execute(context, code,
  change_request_id, fields)` -> `EditChangeRequestResult(change_request, error)`.
- `TransitionChangeRequest(repository, roles, audit_log).execute(context, code,
  change_request_id, action, *, decision_date=None, decision_medium=None)`
  -> `TransitionChangeRequestResult(change_request, error)`.
- `ListChangeRequests(repository, roles).read(context, code)` -> `list[ChangeRequestView]`.

Business rejections are returned and audited (entity "change_request", outcome rejected,
`new_value={"error": code}`); an unknown project or change request is raised and not audited.
"""

import json
from dataclasses import replace
from unittest.mock import create_autospec

import pytest

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.access.domain.project_roles import ProjectRole
from backend.app.audit.domain.event import Outcome
from backend.app.audit.domain.ports import AuditLog
from backend.app.changes.application.create_change_request import CreateChangeRequest
from backend.app.changes.application.edit_change_request import EditChangeRequest
from backend.app.changes.application.list_change_requests import ListChangeRequests
from backend.app.changes.application.transition_change_request import TransitionChangeRequest
from backend.app.changes.application.view import ChangeRequestView
from backend.app.changes.domain.errors import (
    ChangeRequestLocked,
    ChangeRequestNotFound,
    Forbidden,
    InvalidField,
    InvalidTransition,
    ProjectNotFound,
)
from backend.app.changes.domain.ports import ChangeRequestRepository, DeliverableDirectory
from backend.app.changes.domain.status import ChangeStatus, DecisionMedium
from backend.app.study.domain.context import Role
from backend.tests.changes.application.support import (
    ARCHITECT,
    CHANGE_ID,
    CODE,
    DATA,
    DECIDED_ON,
    DECIDERS,
    DELIVERABLE_ID,
    EDITORS,
    LINK,
    OTHER_DELIVERABLE_ID,
    PROJECT,
    PROJECT_DIRECTOR,
    a_change,
    a_context,
    a_decided_change,
    events,
    rejected,
)


@pytest.fixture
def repo():
    repository = create_autospec(ChangeRequestRepository, spec_set=True, instance=True)
    repository.get_project.return_value = PROJECT
    return repository


@pytest.fixture
def deliverables():
    directory = create_autospec(DeliverableDirectory, spec_set=True, instance=True)
    directory.deliverable_ids.return_value = frozenset({DELIVERABLE_ID})
    return directory


@pytest.fixture
def roles():
    reader = create_autospec(ProjectRoleReader, spec_set=True, instance=True)
    reader.roles_of.return_value = PROJECT_DIRECTOR
    return reader


@pytest.fixture
def audit_log():
    return create_autospec(AuditLog, spec_set=True, instance=True)


@pytest.fixture
def creator(repo, deliverables, roles, audit_log):
    repo.add.side_effect = lambda project_id, change: replace(change, id=CHANGE_ID)
    return CreateChangeRequest(repo, deliverables, roles, audit_log)


@pytest.fixture
def editor(repo, deliverables, roles, audit_log):
    repo.get.return_value = a_change()
    return EditChangeRequest(repo, deliverables, roles, audit_log)


@pytest.fixture
def transitioner(repo, roles, audit_log):
    return TransitionChangeRequest(repo, roles, audit_log)


class TestCreate:
    def test_a_new_change_is_a_version_1_proposal_and_it_is_audited(self, creator, repo, audit_log):
        result = creator.execute(a_context(), CODE, DATA)

        assert result.error is None
        saved = result.change_request.change_request
        assert (saved.id, saved.status, saved.version) == (CHANGE_ID, ChangeStatus.PROPOSED, 1)
        assert saved.affected_documents == (LINK, DELIVERABLE_ID)
        repo.get_project.assert_called_once_with(CODE, lock=True)
        repo.add.assert_called_once()
        assert repo.add.call_args.args[0] == "project-1"
        (event,) = events(audit_log)
        assert (event.entity, event.entity_id, event.action, event.version, event.outcome) == (
            "change_request",
            CHANGE_ID,
            "create",
            1,
            Outcome.OK,
        )
        assert (event.new_value["status"], event.new_value["version"]) == ("proposed", 1)
        assert event.new_value["impact"] == DATA["impact"]
        json.dumps(event.new_value)

    def test_the_view_carries_the_permissions_of_the_creator(self, creator):
        result = creator.execute(a_context(), CODE, DATA)

        assert isinstance(result.change_request, ChangeRequestView)
        assert result.change_request.permissions.can_edit is True
        assert result.change_request.permissions.actions == ("analyze",)

    def test_an_unknown_project_is_raised_and_not_audited(self, creator, repo, audit_log):
        repo.get_project.return_value = None

        with pytest.raises(ProjectNotFound):
            creator.execute(a_context(), CODE, DATA)

        repo.add.assert_not_called()
        audit_log.record.assert_not_called()

    @pytest.mark.parametrize(
        "project_roles",
        [
            frozenset(),
            frozenset({ProjectRole.LICENSED_SIGNATORY}),
            frozenset({ProjectRole.SPONSOR}),
        ],
    )
    def test_without_edition_it_is_forbidden_and_audited(
        self, creator, repo, roles, audit_log, project_roles
    ):
        roles.roles_of.return_value = project_roles

        result = creator.execute(a_context(role=Role.ARCHITECT), CODE, DATA)

        assert isinstance(result.error, Forbidden)
        assert result.error.allowed == EDITORS
        assert result.change_request is None
        repo.add.assert_not_called()
        (event,) = rejected(audit_log)
        assert (event.entity, event.entity_id, event.action, event.new_value) == (
            "change_request",
            CODE,
            "create",
            {"error": "forbidden"},
        )

    def test_any_editing_function_creates(self, creator, roles):
        roles.roles_of.return_value = ARCHITECT

        result = creator.execute(a_context(role=Role.ARCHITECT), CODE, DATA)

        assert result.error is None

    @pytest.mark.parametrize(
        ("data", "field"),
        [
            ({**DATA, "origin": " "}, "origin"),
            ({**DATA, "recommendation": ""}, "recommendation"),
            ({**DATA, "affected_documents": ["ftp://example.test/a"]}, "affected_documents"),
            (
                {
                    **DATA,
                    "impact": {**DATA["impact"], "design": {"applies": True, "description": ""}},
                },
                "impact.design",
            ),
            (None, "fields"),
        ],
    )
    def test_invalid_input_is_returned_and_audited(self, creator, repo, audit_log, data, field):
        result = creator.execute(a_context(), CODE, data)

        assert isinstance(result.error, InvalidField)
        assert result.error.field == field
        repo.add.assert_not_called()
        (event,) = rejected(audit_log)
        assert (event.action, event.new_value) == ("create", {"error": "invalid_field"})

    def test_a_deliverable_of_another_project_is_refused_and_audited(
        self, creator, repo, deliverables, audit_log
    ):
        data = {**DATA, "affected_documents": [OTHER_DELIVERABLE_ID]}

        result = creator.execute(a_context(), CODE, data)

        assert isinstance(result.error, InvalidField)
        assert result.error.field == "affected_documents"
        deliverables.deliverable_ids.assert_called_with("project-1")
        repo.add.assert_not_called()
        assert len(rejected(audit_log)) == 1

    def test_a_deliverable_of_the_project_is_accepted(self, creator, deliverables):
        result = creator.execute(
            a_context(), CODE, {**DATA, "affected_documents": [DELIVERABLE_ID]}
        )

        assert result.error is None
        assert result.change_request.change_request.affected_documents == (DELIVERABLE_ID,)

    def test_the_permission_is_checked_before_the_data(self, creator, roles, audit_log):
        roles.roles_of.return_value = frozenset()

        result = creator.execute(a_context(role=Role.ARCHITECT), CODE, None)

        assert isinstance(result.error, Forbidden)
        assert rejected(audit_log)[0].new_value == {"error": "forbidden"}


class TestEdit:
    def test_an_editor_changes_a_field_and_it_is_audited(self, editor, repo, audit_log):
        result = editor.execute(a_context(), CODE, CHANGE_ID, {"cause": "Otra causa (sample)"})

        assert result.error is None
        edited = result.change_request.change_request
        assert (edited.cause, edited.status, edited.version) == (
            "Otra causa (sample)",
            ChangeStatus.PROPOSED,
            1,
        )
        repo.get.assert_called_once_with("project-1", CHANGE_ID, lock=True)
        repo.save.assert_called_once_with(edited)
        (event,) = events(audit_log)
        assert (event.entity, event.entity_id, event.action, event.version) == (
            "change_request",
            CHANGE_ID,
            "update",
            1,
        )
        assert event.old_value == {"cause": DATA["cause"]}
        assert event.new_value == {"cause": "Otra causa (sample)"}

    def test_the_audit_of_structured_fields_is_serializable(self, editor, audit_log):
        impact = {**DATA["impact"], "design": {"applies": True, "description": "Planos (sample)."}}

        result = editor.execute(
            a_context(), CODE, CHANGE_ID, {"impact": impact, "options": ["Una (sample)"]}
        )

        assert result.error is None
        (event,) = events(audit_log)
        assert set(event.new_value) == {"impact", "options"}
        assert event.new_value["impact"] == impact
        json.dumps(event.old_value)
        json.dumps(event.new_value)

    def test_an_unknown_project_is_raised(self, editor, repo, audit_log):
        repo.get_project.return_value = None

        with pytest.raises(ProjectNotFound):
            editor.execute(a_context(), CODE, CHANGE_ID, {"cause": "x"})

        audit_log.record.assert_not_called()

    def test_an_unknown_change_request_is_raised(self, editor, repo, audit_log):
        repo.get.return_value = None

        with pytest.raises(ChangeRequestNotFound):
            editor.execute(a_context(), CODE, "change-request-999", {"cause": "x"})

        repo.save.assert_not_called()
        audit_log.record.assert_not_called()

    def test_without_edition_it_is_forbidden_and_audited(self, editor, repo, roles, audit_log):
        roles.roles_of.return_value = frozenset()

        result = editor.execute(a_context(role=Role.ARCHITECT), CODE, CHANGE_ID, {"cause": "x"})

        assert isinstance(result.error, Forbidden)
        repo.save.assert_not_called()
        (event,) = rejected(audit_log)
        assert (event.entity_id, event.action, event.version, event.new_value) == (
            CHANGE_ID,
            "update",
            1,
            {"error": "forbidden"},
        )

    @pytest.mark.parametrize(
        "status", [ChangeStatus.APPROVED, ChangeStatus.REJECTED, ChangeStatus.IMPLEMENTED]
    )
    def test_a_decided_change_is_locked_and_audited(self, editor, repo, audit_log, status):
        repo.get.return_value = a_decided_change(status)

        result = editor.execute(a_context(), CODE, CHANGE_ID, {"decision": "Otra (sample)"})

        assert isinstance(result.error, ChangeRequestLocked)
        repo.save.assert_not_called()
        (event,) = rejected(audit_log)
        assert (event.action, event.version, event.new_value) == (
            "update",
            3,
            {"error": "change_request_locked"},
        )

    @pytest.mark.parametrize(
        ("fields", "field"),
        [
            ({}, "fields"),
            (None, "fields"),
            ({"status": "approved"}, "status"),
            ({"cause": " "}, "cause"),
            ({"affected_documents": [OTHER_DELIVERABLE_ID]}, "affected_documents"),
        ],
    )
    def test_invalid_input_is_returned_and_audited(self, editor, repo, audit_log, fields, field):
        result = editor.execute(a_context(), CODE, CHANGE_ID, fields)

        assert isinstance(result.error, InvalidField)
        assert result.error.field == field
        repo.save.assert_not_called()
        (event,) = rejected(audit_log)
        assert event.new_value == {"error": "invalid_field"}


class TestTransition:
    def test_the_team_analyzes_a_proposal(self, transitioner, repo, roles, audit_log):
        repo.get.return_value = a_change()
        roles.roles_of.return_value = ARCHITECT

        result = transitioner.execute(a_context(role=Role.ARCHITECT), CODE, CHANGE_ID, "analyze")

        assert result.error is None
        analyzed = result.change_request.change_request
        assert (analyzed.status, analyzed.version) == (ChangeStatus.ANALYZED, 2)
        repo.get.assert_called_once_with("project-1", CHANGE_ID, lock=True)
        repo.save.assert_called_once_with(analyzed)
        (event,) = events(audit_log)
        assert (event.entity, event.entity_id, event.action, event.version) == (
            "change_request",
            CHANGE_ID,
            "analyze",
            2,
        )
        assert event.old_value == {"status": "proposed", "version": 1}
        assert event.new_value == {"status": "analyzed", "version": 2}

    @pytest.mark.parametrize(
        ("action", "status", "medium"),
        [
            ("approve", ChangeStatus.APPROVED, DecisionMedium.SIGNATURE),
            ("reject", ChangeStatus.REJECTED, DecisionMedium.MEETING),
        ],
    )
    def test_the_project_director_records_the_decision_of_the_promoter(
        self, transitioner, repo, audit_log, action, status, medium
    ):
        repo.get.return_value = a_change(ChangeStatus.ANALYZED, 2)

        result = transitioner.execute(
            a_context(user_id="project-director"),
            CODE,
            CHANGE_ID,
            action,
            decision_date="2026-12-15",
            decision_medium=medium.value,
        )

        assert result.error is None
        decided = result.change_request.change_request
        assert (decided.status, decided.version) == (status, 3)
        assert (decided.decision_date, decided.decision_medium, decided.decided_by) == (
            DECIDED_ON,
            medium,
            "project-director",
        )
        repo.save.assert_called_once_with(decided)
        (event,) = events(audit_log)
        assert (event.action, event.version, event.user_id, event.outcome) == (
            action,
            3,
            "project-director",
            Outcome.OK,
        )
        assert event.old_value == {"status": "analyzed", "version": 2}
        assert event.new_value == {
            "status": status.value,
            "version": 3,
            "decision_date": "2026-12-15",
            "decision_medium": medium.value,
        }

    def test_a_decided_change_has_no_edition_left(self, transitioner, repo):
        repo.get.return_value = a_change(ChangeStatus.ANALYZED, 2)

        result = transitioner.execute(
            a_context(),
            CODE,
            CHANGE_ID,
            "approve",
            decision_date="2026-12-15",
            decision_medium="email",
        )

        assert result.change_request.permissions.can_edit is False
        assert result.change_request.permissions.actions == ("implement",)

    @pytest.mark.parametrize("action", ["approve", "reject"])
    @pytest.mark.parametrize(
        ("role", "project_roles"),
        [
            (Role.PARTNER, frozenset()),
            (Role.DIRECTOR, frozenset()),
            (Role.ARCHITECT, frozenset({ProjectRole.ARCHITECT})),
            (Role.TECHNICAL_LEAD, frozenset({ProjectRole.TECHNICAL_LEAD})),
            (Role.ARCHITECT, frozenset({ProjectRole.SPONSOR})),
        ],
    )
    def test_only_the_project_director_decides_and_the_refusal_is_audited(
        self, transitioner, repo, roles, audit_log, action, role, project_roles
    ):
        repo.get.return_value = a_change(ChangeStatus.ANALYZED, 2)
        roles.roles_of.return_value = project_roles

        result = transitioner.execute(
            a_context(role=role),
            CODE,
            CHANGE_ID,
            action,
            decision_date="2026-12-15",
            decision_medium="email",
        )

        assert isinstance(result.error, Forbidden)
        assert result.error.allowed == DECIDERS
        repo.save.assert_not_called()
        (event,) = rejected(audit_log)
        assert (event.entity_id, event.action, event.version, event.new_value) == (
            CHANGE_ID,
            action,
            2,
            {"error": "forbidden"},
        )

    def test_without_edition_analyzing_is_forbidden(self, transitioner, repo, roles, audit_log):
        repo.get.return_value = a_change()
        roles.roles_of.return_value = frozenset()

        result = transitioner.execute(a_context(role=Role.ARCHITECT), CODE, CHANGE_ID, "analyze")

        assert isinstance(result.error, Forbidden)
        assert result.error.allowed == EDITORS
        repo.save.assert_not_called()
        assert len(rejected(audit_log)) == 1

    @pytest.mark.parametrize(
        ("missing", "field"),
        [("decision_date", "decision_date"), ("decision_medium", "decision_medium")],
    )
    def test_the_decision_needs_date_and_medium_and_the_refusal_is_audited(
        self, transitioner, repo, audit_log, missing, field
    ):
        repo.get.return_value = a_change(ChangeStatus.ANALYZED, 2)
        decision = {"decision_date": "2026-12-15", "decision_medium": "email"}
        decision[missing] = None

        result = transitioner.execute(a_context(), CODE, CHANGE_ID, "reject", **decision)

        assert isinstance(result.error, InvalidField)
        assert result.error.field == field
        repo.save.assert_not_called()
        (event,) = rejected(audit_log)
        assert (event.action, event.version, event.new_value) == (
            "reject",
            2,
            {"error": "invalid_field"},
        )

    def test_the_team_implements_an_approved_change(self, transitioner, repo, roles, audit_log):
        repo.get.return_value = a_decided_change()
        roles.roles_of.return_value = ARCHITECT

        result = transitioner.execute(a_context(role=Role.ARCHITECT), CODE, CHANGE_ID, "implement")

        assert result.error is None
        implemented = result.change_request.change_request
        assert (implemented.status, implemented.version) == (ChangeStatus.IMPLEMENTED, 4)
        assert implemented.decided_by == "project-director"
        (event,) = events(audit_log)
        assert (event.action, event.version) == ("implement", 4)

    @pytest.mark.parametrize(
        ("change", "action"),
        [
            (a_change(), "approve"),
            (a_change(), "implement"),
            (a_change(ChangeStatus.ANALYZED, 2), "analyze"),
            (a_change(ChangeStatus.ANALYZED, 2), "implement"),
            (a_decided_change(ChangeStatus.REJECTED), "implement"),
            (a_decided_change(ChangeStatus.REJECTED), "approve"),
            (a_decided_change(ChangeStatus.IMPLEMENTED, 4), "implement"),
            (a_change(), "publish"),
            (a_change(), None),
        ],
    )
    def test_an_invalid_transition_is_refused_and_audited(
        self, transitioner, repo, audit_log, change, action
    ):
        repo.get.return_value = change

        result = transitioner.execute(
            a_context(),
            CODE,
            CHANGE_ID,
            action,
            decision_date="2026-12-15",
            decision_medium="email",
        )

        assert isinstance(result.error, InvalidTransition)
        repo.save.assert_not_called()
        (event,) = rejected(audit_log)
        assert (event.action, event.version, event.new_value) == (
            str(action),
            change.version,
            {"error": "invalid_transition"},
        )

    def test_an_invalid_transition_wins_over_the_permission(
        self, transitioner, repo, roles, audit_log
    ):
        repo.get.return_value = a_decided_change(ChangeStatus.REJECTED)
        roles.roles_of.return_value = frozenset()

        result = transitioner.execute(a_context(role=Role.ARCHITECT), CODE, CHANGE_ID, "implement")

        assert isinstance(result.error, InvalidTransition)

    def test_an_unknown_change_request_is_raised_and_not_audited(
        self, transitioner, repo, audit_log
    ):
        repo.get.return_value = None

        with pytest.raises(ChangeRequestNotFound):
            transitioner.execute(a_context(), CODE, "change-request-999", "analyze")

        audit_log.record.assert_not_called()

    def test_an_unknown_project_is_raised_and_not_audited(self, transitioner, repo, audit_log):
        repo.get_project.return_value = None

        with pytest.raises(ProjectNotFound):
            transitioner.execute(a_context(), CODE, CHANGE_ID, "analyze")

        audit_log.record.assert_not_called()


class TestList:
    def test_lists_each_change_with_the_permissions_of_the_asker(self, repo):
        roles = create_autospec(ProjectRoleReader, spec_set=True, instance=True)
        roles.roles_of.return_value = PROJECT_DIRECTOR
        repo.list.return_value = [
            a_change(id="change-request-1"),
            a_change(ChangeStatus.ANALYZED, 2, id="change-request-2"),
            a_decided_change(id="change-request-3"),
            a_decided_change(ChangeStatus.REJECTED, id="change-request-4"),
        ]

        views = ListChangeRequests(repo, roles).read(a_context(), CODE)

        assert [view.change_request.id for view in views] == [
            "change-request-1",
            "change-request-2",
            "change-request-3",
            "change-request-4",
        ]
        assert [(view.permissions.can_edit, view.permissions.actions) for view in views] == [
            (True, ("analyze",)),
            (True, ("approve", "reject")),
            (False, ("implement",)),
            (False, ()),
        ]
        repo.list.assert_called_once_with("project-1")

    def test_the_rest_of_the_team_does_not_see_the_decision(self, repo, roles):
        roles.roles_of.return_value = ARCHITECT
        repo.list.return_value = [a_change(ChangeStatus.ANALYZED, 2)]

        (view,) = ListChangeRequests(repo, roles).read(a_context(role=Role.ARCHITECT), CODE)

        assert (view.permissions.can_edit, view.permissions.actions) == (True, ())

    def test_a_reader_has_no_permissions(self, repo, roles):
        roles.roles_of.return_value = frozenset()
        repo.list.return_value = [a_change()]

        (view,) = ListChangeRequests(repo, roles).read(a_context(role=Role.ADMINISTRATION), CODE)

        assert (view.permissions.can_edit, view.permissions.actions) == (False, ())

    def test_an_empty_project_has_no_changes(self, repo, roles):
        repo.list.return_value = []

        assert ListChangeRequests(repo, roles).read(a_context(), CODE) == []

    def test_reading_saves_nothing(self, repo, roles):
        repo.list.return_value = [a_change()]

        ListChangeRequests(repo, roles).read(a_context(), CODE)

        repo.add.assert_not_called()
        repo.save.assert_not_called()

    def test_an_unknown_project_is_raised(self, repo, roles):
        repo.get_project.return_value = None

        with pytest.raises(ProjectNotFound):
            ListChangeRequests(repo, roles).read(a_context(), CODE)

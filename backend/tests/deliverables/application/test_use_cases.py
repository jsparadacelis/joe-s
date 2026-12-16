"""Deliverable use cases (RGB-36) with simulated ports: permissions, auditing and versions.

Names fixed here: `backend.app.deliverables.application.{create_deliverable,
edit_deliverable, transition_deliverable, list_deliverables}`.
- CreateDeliverable(repo, roles, audit_log, clock).execute(context, code, data)
  -> CreateDeliverableResult(deliverable, error)
- EditDeliverable(repo, roles, audit_log).execute(context, code, deliverable_id, fields)
  -> EditDeliverableResult(deliverable, error)
- TransitionDeliverable(repo, roles, audit_log, clock).execute(context, code, id, action)
  -> TransitionDeliverableResult(deliverable, error)
- ListDeliverables(repo, roles).read(context, code) -> list[DeliverableView]
- A `DeliverableView` carries the deliverable and the permissions of the person asking.
"""

from dataclasses import replace
from unittest.mock import create_autospec

import pytest

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.access.domain.project_roles import ProjectRole
from backend.app.audit.domain.event import Outcome
from backend.app.audit.domain.ports import AuditLog
from backend.app.deliverables.application.create_deliverable import CreateDeliverable
from backend.app.deliverables.application.edit_deliverable import EditDeliverable
from backend.app.deliverables.application.list_deliverables import ListDeliverables
from backend.app.deliverables.application.transition_deliverable import TransitionDeliverable
from backend.app.deliverables.application.view import DeliverableView
from backend.app.deliverables.domain.deliverable import DocumentStatus
from backend.app.deliverables.domain.errors import (
    DeliverableLocked,
    DeliverableNotFound,
    Forbidden,
    InvalidField,
    InvalidLink,
    InvalidTransition,
    ProjectNotFound,
)
from backend.app.deliverables.domain.ports import DeliverableRepository
from backend.app.study.domain.context import Role
from backend.tests.deliverables.application.support import (
    AT,
    CODE,
    DATA,
    EDITOR,
    LINK,
    NAME,
    PROJECT,
    SIGNATORY,
    TECHNICAL_LEAD,
    a_context,
    a_deliverable,
    events,
    rejected,
)


@pytest.fixture
def repo():
    return create_autospec(DeliverableRepository, spec_set=True, instance=True)


@pytest.fixture
def roles():
    reader = create_autospec(ProjectRoleReader, spec_set=True, instance=True)
    reader.roles_of.return_value = EDITOR
    return reader


@pytest.fixture
def audit_log():
    return create_autospec(AuditLog, spec_set=True, instance=True)


@pytest.fixture
def clock():
    return lambda: AT


class TestCreate:
    def test_a_new_deliverable_is_a_version_1_draft_of_the_current_phase(
        self, repo, roles, audit_log, clock
    ):
        repo.get_project.return_value = PROJECT
        repo.add.side_effect = lambda project_id, deliverable: replace(
            deliverable, id="deliverable-1"
        )

        result = CreateDeliverable(repo, roles, audit_log, clock).execute(a_context(), CODE, DATA)

        assert result.error is None
        saved = result.deliverable.deliverable
        assert (saved.id, saved.version, saved.status) == (
            "deliverable-1",
            1,
            DocumentStatus.DRAFT,
        )
        assert (saved.phase, saved.author) == (4, "demo-user")
        repo.add.assert_called_once()
        (event,) = events(audit_log)
        assert (event.entity, event.entity_id, event.action, event.version) == (
            "deliverable",
            "deliverable-1",
            "create",
            1,
        )
        assert event.new_value == {
            "name": NAME,
            "folder_link": LINK,
            "phase": 4,
            "status": "draft",
            "version": 1,
        }
        assert event.outcome is Outcome.OK

    def test_an_unknown_project_is_raised(self, repo, roles, audit_log, clock):
        repo.get_project.return_value = None

        with pytest.raises(ProjectNotFound):
            CreateDeliverable(repo, roles, audit_log, clock).execute(a_context(), CODE, DATA)

        repo.add.assert_not_called()

    @pytest.mark.parametrize(
        "project_roles",
        [
            frozenset(),
            frozenset({ProjectRole.LICENSED_SIGNATORY}),
            frozenset({ProjectRole.SITE_MANAGEMENT}),
        ],
    )
    def test_without_edition_it_is_forbidden_and_audited(
        self, repo, roles, audit_log, clock, project_roles
    ):
        repo.get_project.return_value = PROJECT
        roles.roles_of.return_value = project_roles

        result = CreateDeliverable(repo, roles, audit_log, clock).execute(a_context(), CODE, DATA)

        assert isinstance(result.error, Forbidden)
        assert result.deliverable is None
        repo.add.assert_not_called()
        (event,) = rejected(audit_log)
        assert (event.action, event.new_value) == ("create", {"error": "forbidden"})

    @pytest.mark.parametrize(
        ("data", "error"),
        [
            ({**DATA, "folder_link": "ftp://example.test/a"}, InvalidLink),
            ({**DATA, "folder_link": "javascript:alert(1)"}, InvalidLink),
            ({**DATA, "name": "  "}, InvalidField),
            ({"name": NAME}, InvalidField),
        ],
    )
    def test_invalid_input_is_returned_and_audited(
        self, repo, roles, audit_log, clock, data, error
    ):
        repo.get_project.return_value = PROJECT

        result = CreateDeliverable(repo, roles, audit_log, clock).execute(a_context(), CODE, data)

        assert isinstance(result.error, error)
        repo.add.assert_not_called()
        (event,) = rejected(audit_log)
        assert event.action == "create"

    def test_the_permissions_of_the_view_come_from_the_policy(self, repo, roles, audit_log, clock):
        repo.get_project.return_value = PROJECT
        repo.add.side_effect = lambda project_id, deliverable: replace(
            deliverable, id="deliverable-1"
        )

        result = CreateDeliverable(repo, roles, audit_log, clock).execute(a_context(), CODE, DATA)

        assert result.deliverable.permissions.can_edit is True
        assert result.deliverable.permissions.actions == ("submit", "archive")


class TestEdit:
    def test_an_editor_changes_name_and_link_and_it_is_audited(self, repo, roles, audit_log):
        repo.get_project.return_value = PROJECT
        repo.get.return_value = a_deliverable()

        result = EditDeliverable(repo, roles, audit_log).execute(
            a_context(), CODE, "deliverable-1", {"name": "Planos (sample)"}
        )

        assert result.error is None
        assert result.deliverable.deliverable.name == "Planos (sample)"
        repo.save.assert_called_once()
        (event,) = events(audit_log)
        assert (event.entity, event.entity_id, event.action, event.version) == (
            "deliverable",
            "deliverable-1",
            "update",
            1,
        )
        assert event.old_value == {"name": NAME}
        assert event.new_value == {"name": "Planos (sample)"}

    def test_an_unknown_deliverable_is_raised(self, repo, roles, audit_log):
        repo.get_project.return_value = PROJECT
        repo.get.return_value = None

        with pytest.raises(DeliverableNotFound):
            EditDeliverable(repo, roles, audit_log).execute(
                a_context(), CODE, "deliverable-999", {"name": "x"}
            )

    def test_without_edition_it_is_forbidden_and_audited(self, repo, roles, audit_log):
        repo.get_project.return_value = PROJECT
        repo.get.return_value = a_deliverable()
        roles.roles_of.return_value = frozenset()

        result = EditDeliverable(repo, roles, audit_log).execute(
            a_context(), CODE, "deliverable-1", {"name": "x"}
        )

        assert isinstance(result.error, Forbidden)
        repo.save.assert_not_called()
        (event,) = rejected(audit_log)
        assert (event.action, event.version, event.new_value) == (
            "update",
            1,
            {"error": "forbidden"},
        )

    @pytest.mark.parametrize(
        "status", [DocumentStatus.ISSUED, DocumentStatus.FINAL, DocumentStatus.ARCHIVED]
    )
    def test_a_locked_deliverable_is_refused_and_audited(self, repo, roles, audit_log, status):
        repo.get_project.return_value = PROJECT
        repo.get.return_value = a_deliverable(status)

        result = EditDeliverable(repo, roles, audit_log).execute(
            a_context(), CODE, "deliverable-1", {"name": "x"}
        )

        assert isinstance(result.error, DeliverableLocked)
        repo.save.assert_not_called()
        (event,) = rejected(audit_log)
        assert (event.action, event.version, event.new_value) == (
            "update",
            1,
            {"error": "deliverable_locked"},
        )

    @pytest.mark.parametrize(
        ("fields", "error"),
        [
            ({"folder_link": "ftp://example.test/a"}, InvalidLink),
            ({"name": " "}, InvalidField),
            ({}, InvalidField),
        ],
    )
    def test_invalid_input_is_returned_and_audited(self, repo, roles, audit_log, fields, error):
        repo.get_project.return_value = PROJECT
        repo.get.return_value = a_deliverable()

        result = EditDeliverable(repo, roles, audit_log).execute(
            a_context(), CODE, "deliverable-1", fields
        )

        assert isinstance(result.error, error)
        repo.save.assert_not_called()
        assert len(rejected(audit_log)) == 1


class TestTransition:
    def test_the_editor_submits_to_review(self, repo, roles, audit_log, clock):
        repo.get_project.return_value = PROJECT
        repo.get.return_value = a_deliverable()

        result = TransitionDeliverable(repo, roles, audit_log, clock).execute(
            a_context(), CODE, "deliverable-1", "submit"
        )

        assert result.error is None
        assert result.deliverable.deliverable.status is DocumentStatus.IN_REVIEW
        repo.save.assert_called_once()
        (event,) = events(audit_log)
        assert (event.action, event.version) == ("submit", 1)
        assert event.old_value == {"status": "draft", "version": 1}
        assert event.new_value == {"status": "in_review", "version": 1}

    def test_only_the_technical_lead_approves(self, repo, roles, audit_log, clock):
        repo.get_project.return_value = PROJECT
        repo.get.return_value = a_deliverable(DocumentStatus.IN_REVIEW)
        roles.roles_of.return_value = TECHNICAL_LEAD

        result = TransitionDeliverable(repo, roles, audit_log, clock).execute(
            a_context(role=Role.TECHNICAL_LEAD),
            CODE,
            "deliverable-1",
            "approve",
        )

        assert result.error is None
        approved = result.deliverable.deliverable
        assert (approved.status, approved.approver) == (DocumentStatus.APPROVED, "demo-user")
        repo.save_version.assert_not_called()

    def test_the_project_team_cannot_approve(self, repo, roles, audit_log, clock):
        repo.get_project.return_value = PROJECT
        repo.get.return_value = a_deliverable(DocumentStatus.IN_REVIEW)

        result = TransitionDeliverable(repo, roles, audit_log, clock).execute(
            a_context(), CODE, "deliverable-1", "approve"
        )

        assert isinstance(result.error, Forbidden)
        repo.save.assert_not_called()
        (event,) = rejected(audit_log)
        assert (event.action, event.version, event.new_value) == (
            "approve",
            1,
            {"error": "forbidden"},
        )

    def test_only_the_signatory_issues_and_the_issued_version_is_kept(
        self, repo, roles, audit_log, clock
    ):
        repo.get_project.return_value = PROJECT
        repo.get.return_value = a_deliverable(
            DocumentStatus.APPROVED, approver="technical-lead", reviewer="technical-lead"
        )
        roles.roles_of.return_value = SIGNATORY

        result = TransitionDeliverable(repo, roles, audit_log, clock).execute(
            a_context(
                role=__import__(
                    "backend.app.study.domain.context", fromlist=["Role"]
                ).Role.ARCHITECT
            ),
            CODE,
            "deliverable-1",
            "issue",
        )

        assert result.error is None
        issued = result.deliverable.deliverable
        assert (issued.status, issued.signatory, issued.issued_at) == (
            DocumentStatus.ISSUED,
            "demo-user",
            AT,
        )
        repo.save_version.assert_called_once_with(issued)
        repo.save.assert_called_once_with(issued)
        (event,) = events(audit_log)
        assert (event.action, event.version) == ("issue", 1)

    def test_without_the_signatory_function_issuing_is_forbidden(
        self, repo, roles, audit_log, clock
    ):
        repo.get_project.return_value = PROJECT
        repo.get.return_value = a_deliverable(DocumentStatus.APPROVED)
        roles.roles_of.return_value = TECHNICAL_LEAD

        result = TransitionDeliverable(repo, roles, audit_log, clock).execute(
            a_context(), CODE, "deliverable-1", "issue"
        )

        assert isinstance(result.error, Forbidden)
        repo.save.assert_not_called()
        repo.save_version.assert_not_called()
        assert len(rejected(audit_log)) == 1

    def test_correcting_opens_version_2_from_the_issued_data(self, repo, roles, audit_log, clock):
        repo.get_project.return_value = PROJECT
        repo.get.return_value = a_deliverable(
            DocumentStatus.ISSUED, signatory="signatory", issued_at=AT
        )

        result = TransitionDeliverable(repo, roles, audit_log, clock).execute(
            a_context(), CODE, "deliverable-1", "correct"
        )

        assert result.error is None
        corrected = result.deliverable.deliverable
        assert (corrected.status, corrected.version) == (DocumentStatus.CORRECTED, 2)
        assert corrected.issued_at is None
        repo.save.assert_called_once_with(corrected)
        repo.save_version.assert_not_called()
        (event,) = events(audit_log)
        assert (event.action, event.version) == ("correct", 2)
        assert event.old_value == {"status": "issued", "version": 1}
        assert event.new_value == {"status": "corrected", "version": 2}

    @pytest.mark.parametrize(
        ("status", "action"),
        [
            (DocumentStatus.DRAFT, "issue"),
            (DocumentStatus.DRAFT, "approve"),
            (DocumentStatus.IN_REVIEW, "submit"),
            (DocumentStatus.APPROVED, "approve"),
            (DocumentStatus.ISSUED, "archive"),
            (DocumentStatus.FINAL, "issue"),
            (DocumentStatus.ARCHIVED, "submit"),
            (DocumentStatus.DRAFT, "publish"),
        ],
    )
    def test_an_invalid_transition_is_refused_and_audited(
        self, repo, roles, audit_log, clock, status, action
    ):
        repo.get_project.return_value = PROJECT
        repo.get.return_value = a_deliverable(status)

        result = TransitionDeliverable(repo, roles, audit_log, clock).execute(
            a_context(), CODE, "deliverable-1", action
        )

        assert isinstance(result.error, InvalidTransition)
        repo.save.assert_not_called()
        (event,) = rejected(audit_log)
        assert (event.action, event.version, event.new_value) == (
            action,
            1,
            {"error": "invalid_transition"},
        )

    def test_an_unknown_deliverable_is_raised(self, repo, roles, audit_log, clock):
        repo.get_project.return_value = PROJECT
        repo.get.return_value = None

        with pytest.raises(DeliverableNotFound):
            TransitionDeliverable(repo, roles, audit_log, clock).execute(
                a_context(), CODE, "deliverable-999", "submit"
            )


class TestList:
    def test_lists_each_deliverable_with_the_permissions_of_the_asker(self, repo, roles):
        repo.get_project.return_value = PROJECT
        repo.list.return_value = [
            a_deliverable(DocumentStatus.IN_REVIEW, id="deliverable-1"),
            a_deliverable(DocumentStatus.APPROVED, id="deliverable-2", version=2),
        ]

        views = ListDeliverables(repo, roles).read(a_context(), CODE)

        assert [view.deliverable.id for view in views] == ["deliverable-1", "deliverable-2"]
        assert all(isinstance(view, DeliverableView) for view in views)
        assert views[0].permissions.actions == ("return_to_draft", "archive")
        assert views[1].permissions.actions == ("archive",)

    def test_the_technical_lead_sees_approve_and_the_edition_it_holds(self, repo, roles):
        repo.get_project.return_value = PROJECT
        repo.list.return_value = [a_deliverable(DocumentStatus.IN_REVIEW)]
        roles.roles_of.return_value = TECHNICAL_LEAD

        (view,) = ListDeliverables(repo, roles).read(a_context(), CODE)

        assert view.permissions.actions == ("return_to_draft", "approve", "archive")
        assert view.permissions.can_edit is True

    def test_the_signatory_sees_issue_on_an_approved_deliverable(self, repo, roles):
        repo.get_project.return_value = PROJECT
        repo.list.return_value = [a_deliverable(DocumentStatus.APPROVED)]
        roles.roles_of.return_value = SIGNATORY

        (view,) = ListDeliverables(repo, roles).read(a_context(), CODE)

        assert view.permissions.actions == ("issue",)

    def test_an_empty_project_has_no_deliverables(self, repo, roles):
        repo.get_project.return_value = PROJECT
        repo.list.return_value = []

        assert ListDeliverables(repo, roles).read(a_context(), CODE) == []

    def test_an_unknown_project_is_raised(self, repo, roles):
        repo.get_project.return_value = None

        with pytest.raises(ProjectNotFound):
            ListDeliverables(repo, roles).read(a_context(), CODE)

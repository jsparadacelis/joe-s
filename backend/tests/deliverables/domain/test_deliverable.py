"""Deliverable lifecycle rules (RGB-36): states, transitions, immutability and links.

Names fixed here: `backend.app.deliverables.domain.deliverable` with `DocumentStatus`,
`Transition`, `Deliverable`, `allowed_transitions`, `permissions_for` and `is_web_link`; errors
in `backend.app.deliverables.domain.errors`.
"""

from dataclasses import replace
from datetime import datetime, timezone

import pytest

from backend.app.deliverables.domain.deliverable import (
    Deliverable,
    DocumentStatus,
    Transition,
    allowed_transitions,
    is_web_link,
    permissions_for,
)
from backend.app.deliverables.domain.errors import (
    DeliverableLocked,
    InvalidField,
    InvalidLink,
    InvalidTransition,
)

AT = datetime(2026, 12, 16, 9, 0, tzinfo=timezone.utc)
NAME = "Memoria de proyecto básico (sample)"
LINK = "https://example.test/documents/basico"

# The PRD lifecycle: status -> the transitions it accepts.
ALLOWED = {
    DocumentStatus.DRAFT: {Transition.SUBMIT, Transition.ARCHIVE},
    DocumentStatus.IN_REVIEW: {
        Transition.RETURN_TO_DRAFT,
        Transition.APPROVE,
        Transition.ARCHIVE,
    },
    DocumentStatus.APPROVED: {Transition.ISSUE, Transition.ARCHIVE},
    DocumentStatus.ISSUED: {Transition.CORRECT, Transition.FINALIZE},
    DocumentStatus.CORRECTED: {Transition.SUBMIT, Transition.ARCHIVE},
    DocumentStatus.FINAL: {Transition.ARCHIVE},
    DocumentStatus.ARCHIVED: set(),
}

TARGET = {
    (DocumentStatus.DRAFT, Transition.SUBMIT): DocumentStatus.IN_REVIEW,
    (DocumentStatus.IN_REVIEW, Transition.RETURN_TO_DRAFT): DocumentStatus.DRAFT,
    (DocumentStatus.IN_REVIEW, Transition.APPROVE): DocumentStatus.APPROVED,
    (DocumentStatus.APPROVED, Transition.ISSUE): DocumentStatus.ISSUED,
    (DocumentStatus.ISSUED, Transition.CORRECT): DocumentStatus.CORRECTED,
    (DocumentStatus.ISSUED, Transition.FINALIZE): DocumentStatus.FINAL,
    (DocumentStatus.DRAFT, Transition.ARCHIVE): DocumentStatus.ARCHIVED,
    (DocumentStatus.IN_REVIEW, Transition.ARCHIVE): DocumentStatus.ARCHIVED,
    (DocumentStatus.APPROVED, Transition.ARCHIVE): DocumentStatus.ARCHIVED,
    (DocumentStatus.FINAL, Transition.ARCHIVE): DocumentStatus.ARCHIVED,
    (DocumentStatus.CORRECTED, Transition.SUBMIT): DocumentStatus.IN_REVIEW,
}


def a_deliverable(status=DocumentStatus.DRAFT, version=1, **changes):
    deliverable = Deliverable(
        id="deliverable-1",
        project_id="project-1",
        name=NAME,
        phase=4,
        status=status,
        version=version,
        author="demo-user",
        reviewer=None,
        approver=None,
        signatory=None,
        issued_at=None,
        folder_link=LINK,
    )
    return replace(deliverable, **changes)


class TestCreate:
    def test_a_new_deliverable_starts_as_version_1_draft(self):
        created = Deliverable.create(
            project_id="project-1",
            name=f"  {NAME}  ",
            folder_link=f"  {LINK}  ",
            phase=4,
            author="demo-user",
        )

        assert created.id == ""
        assert (created.project_id, created.phase) == ("project-1", 4)
        assert (created.status, created.version) == (DocumentStatus.DRAFT, 1)
        assert created.name == NAME
        assert created.folder_link == LINK
        assert (created.author, created.approver, created.signatory) == ("demo-user", None, None)
        assert created.issued_at is None

    @pytest.mark.parametrize("name", ["", "   ", "x" * 301])
    def test_the_name_is_required_and_bounded(self, name):
        with pytest.raises(InvalidField):
            Deliverable.create(
                project_id="project-1",
                name=name,
                folder_link=LINK,
                phase=4,
                author="demo-user",
            )

    @pytest.mark.parametrize(
        "link",
        [
            "",
            "   ",
            "ftp://example.test/a",
            "javascript:alert(1)",
            "example.test/a",
            "https://",
            "http://example.test/a b",
        ],
    )
    def test_only_http_and_https_links(self, link):
        with pytest.raises(InvalidLink) as error:
            Deliverable.create(
                project_id="project-1",
                name=NAME,
                folder_link=link,
                phase=4,
                author="demo-user",
            )

        assert error.value.code == "invalid_link"

    @pytest.mark.parametrize(
        "link", ["http://example.test/a", "https://example.test/a?x=1", "https://example.test"]
    )
    def test_web_links_are_accepted(self, link):
        assert is_web_link(link) is True

    @pytest.mark.parametrize(
        "link", ["ftp://example.test/a", "javascript:alert(1)", "example.test", "https://"]
    )
    def test_non_web_links_are_refused(self, link):
        assert is_web_link(link) is False


class TestTransitions:
    @pytest.mark.parametrize("status", list(DocumentStatus))
    def test_the_allowed_transitions_of_each_status(self, status):
        assert set(allowed_transitions(status)) == ALLOWED[status]

    @pytest.mark.parametrize("status", list(DocumentStatus))
    @pytest.mark.parametrize("transition", list(Transition))
    def test_every_transition_is_accepted_or_refused_by_the_table(self, status, transition):
        deliverable = a_deliverable(status)

        if transition in ALLOWED[status]:
            result = deliverable.transition(transition, actor="demo-user", at=AT)
            assert result.status is TARGET[(status, transition)]
        else:
            with pytest.raises(InvalidTransition) as error:
                deliverable.transition(transition, actor="demo-user", at=AT)
            assert error.value.code == "invalid_transition"
            assert error.value.status is status
            assert error.value.transition == transition.value

    def test_approving_records_who_reviewed_and_approved(self):
        result = a_deliverable(DocumentStatus.IN_REVIEW).transition(
            Transition.APPROVE, actor="technical-lead", at=AT
        )

        assert result.status is DocumentStatus.APPROVED
        assert (result.reviewer, result.approver) == ("technical-lead", "technical-lead")
        assert result.version == 1

    def test_issuing_records_the_signatory_and_the_moment(self):
        result = a_deliverable(DocumentStatus.APPROVED).transition(
            Transition.ISSUE, actor="signatory", at=AT
        )

        assert result.status is DocumentStatus.ISSUED
        assert (result.signatory, result.issued_at) == ("signatory", AT)
        assert result.version == 1

    def test_returning_to_draft_keeps_the_approval_empty(self):
        result = a_deliverable(DocumentStatus.IN_REVIEW).transition(
            Transition.RETURN_TO_DRAFT, actor="demo-user", at=AT
        )

        assert (result.status, result.approver, result.reviewer) == (
            DocumentStatus.DRAFT,
            None,
            None,
        )

    def test_correcting_opens_version_n_plus_1_with_the_issued_data(self):
        issued = a_deliverable(
            DocumentStatus.ISSUED,
            version=3,
            reviewer="technical-lead",
            approver="technical-lead",
            signatory="signatory",
            issued_at=AT,
        )

        corrected = issued.transition(Transition.CORRECT, actor="demo-user", at=AT)

        assert (corrected.status, corrected.version) == (DocumentStatus.CORRECTED, 4)
        assert (corrected.name, corrected.folder_link, corrected.author, corrected.phase) == (
            issued.name,
            issued.folder_link,
            issued.author,
            issued.phase,
        )
        assert (corrected.approver, corrected.reviewer, corrected.signatory) == (None, None, None)
        assert corrected.issued_at is None

    def test_finalizing_keeps_the_issued_version(self):
        result = a_deliverable(
            DocumentStatus.ISSUED, signatory="signatory", issued_at=AT
        ).transition(Transition.FINALIZE, actor="demo-user", at=AT)

        assert (result.status, result.version) == (DocumentStatus.FINAL, 1)
        assert (result.signatory, result.issued_at) == ("signatory", AT)

    def test_archiving_keeps_the_version(self):
        result = a_deliverable(DocumentStatus.APPROVED, version=2).transition(
            Transition.ARCHIVE, actor="demo-user", at=AT
        )

        assert (result.status, result.version) == (DocumentStatus.ARCHIVED, 2)


class TestEditing:
    @pytest.mark.parametrize(
        "status",
        [
            DocumentStatus.DRAFT,
            DocumentStatus.IN_REVIEW,
            DocumentStatus.APPROVED,
            DocumentStatus.CORRECTED,
        ],
    )
    def test_the_working_states_are_editable(self, status):
        edited = a_deliverable(status).edit(
            name="  Planos (sample)  ", folder_link="https://example.test/planos"
        )

        assert edited.name == "Planos (sample)"
        assert edited.folder_link == "https://example.test/planos"
        assert edited.status is status

    @pytest.mark.parametrize(
        "status", [DocumentStatus.ISSUED, DocumentStatus.FINAL, DocumentStatus.ARCHIVED]
    )
    def test_issued_final_and_archived_are_locked(self, status):
        with pytest.raises(DeliverableLocked) as error:
            a_deliverable(status).edit(name="Other (sample)")

        assert error.value.code == "deliverable_locked"
        assert error.value.status is status

    def test_an_edit_can_change_only_the_link(self):
        edited = a_deliverable().edit(folder_link="https://example.test/other")

        assert (edited.name, edited.folder_link) == (NAME, "https://example.test/other")

    def test_an_edit_validates_the_link(self):
        with pytest.raises(InvalidLink):
            a_deliverable().edit(folder_link="ftp://example.test/a")

    def test_an_edit_validates_the_name(self):
        with pytest.raises(InvalidField):
            a_deliverable().edit(name=" ")


class TestPermissions:
    ALL = {"can_edit_project": True, "can_approve": True, "can_issue": True}

    @pytest.mark.parametrize(
        ("status", "actions"),
        [
            (DocumentStatus.DRAFT, ("submit", "archive")),
            (DocumentStatus.IN_REVIEW, ("return_to_draft", "approve", "archive")),
            (DocumentStatus.APPROVED, ("issue", "archive")),
            (DocumentStatus.ISSUED, ("correct", "finalize")),
            (DocumentStatus.CORRECTED, ("submit", "archive")),
            (DocumentStatus.FINAL, ("archive",)),
            (DocumentStatus.ARCHIVED, ()),
        ],
    )
    def test_with_every_permission_the_actions_follow_the_status(self, status, actions):
        permissions = permissions_for(a_deliverable(status), **self.ALL)

        assert permissions.actions == actions

    @pytest.mark.parametrize(
        ("status", "can_edit"),
        [
            (DocumentStatus.DRAFT, True),
            (DocumentStatus.IN_REVIEW, True),
            (DocumentStatus.APPROVED, True),
            (DocumentStatus.CORRECTED, True),
            (DocumentStatus.ISSUED, False),
            (DocumentStatus.FINAL, False),
            (DocumentStatus.ARCHIVED, False),
        ],
    )
    def test_editing_follows_the_status(self, status, can_edit):
        permissions = permissions_for(
            a_deliverable(status), can_edit_project=True, can_approve=False, can_issue=False
        )

        assert permissions.can_edit is can_edit

    def test_without_permissions_there_are_no_actions(self):
        permissions = permissions_for(
            a_deliverable(DocumentStatus.DRAFT),
            can_edit_project=False,
            can_approve=False,
            can_issue=False,
        )

        assert (permissions.can_edit, permissions.actions) == (False, ())

    def test_approving_does_not_issue_and_the_other_way_round(self):
        approving = permissions_for(
            a_deliverable(DocumentStatus.IN_REVIEW),
            can_edit_project=False,
            can_approve=True,
            can_issue=False,
        )
        issuing = permissions_for(
            a_deliverable(DocumentStatus.APPROVED),
            can_edit_project=False,
            can_approve=False,
            can_issue=True,
        )

        assert approving.actions == ("approve",)
        assert issuing.actions == ("issue",)

    def test_the_editor_of_the_project_does_not_approve_nor_issue(self):
        permissions = permissions_for(
            a_deliverable(DocumentStatus.IN_REVIEW),
            can_edit_project=True,
            can_approve=False,
            can_issue=False,
        )

        assert permissions.actions == ("return_to_draft", "archive")

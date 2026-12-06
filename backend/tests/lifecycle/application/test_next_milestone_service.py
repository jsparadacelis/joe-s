"""RGB-11 (B): read and change the next milestone of a project.

Contract:
- NextMilestoneService(repo: LifecycleRepository, audit: AuditLog, project_roles: ProjectRoleReader)
- read(context, code) -> MilestoneView(name, due_on, can_edit); the project is read without a lock;
  an unknown project raises ProjectNotFound.
- change(context, code, name, due_on) -> MilestoneChange(view | None, error | None). Order: project
  (raised 404), authority (NoMilestoneAuthority), validation (MilestoneFieldError). Rejections are
  returned and audited with outcome rejected; a change writes the columns and audits old and new.
"""

from datetime import date
from unittest.mock import create_autospec

import pytest

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.access.domain.project_roles import ProjectRole
from backend.app.audit.domain.event import Outcome
from backend.app.audit.domain.ports import AuditLog
from backend.app.lifecycle.application.next_milestone_service import (
    MilestoneView,
    NextMilestoneService,
)
from backend.app.lifecycle.domain.errors import (
    MilestoneFieldError,
    NoMilestoneAuthority,
    ProjectNotFound,
)
from backend.app.lifecycle.domain.next_milestone import NextMilestone
from backend.app.lifecycle.domain.ports import LifecycleRepository
from backend.app.lifecycle.domain.project import Project
from backend.app.study.domain.context import RequestContext, Role

CODE = "PRY-EJ-001"


def a_project(**overrides):
    values = {
        "id": "project-1",
        "study_id": "demo-study",
        "code": CODE,
        "name": "House (sample)",
        "current_phase": 2,
        "next_milestone": "Brief delivery (sample)",
        "next_milestone_on": date(2026, 12, 1),
    }
    return Project(**{**values, **overrides})


def a_context(role=Role.ARCHITECT):
    return RequestContext(study_id="demo-study", user_id="demo-user", role=role)


@pytest.fixture
def repo():
    repo = create_autospec(LifecycleRepository, spec_set=True, instance=True)
    repo.get_project.return_value = a_project()
    return repo


@pytest.fixture
def audit():
    return create_autospec(AuditLog, spec_set=True, instance=True)


@pytest.fixture
def project_roles():
    """The caller directs the project by default: refusals empty it."""
    reader = create_autospec(ProjectRoleReader, spec_set=True, instance=True)
    reader.roles_of.return_value = frozenset({ProjectRole.PROJECT_DIRECTOR})
    return reader


@pytest.fixture
def service(repo, audit, project_roles):
    return NextMilestoneService(repo, audit, project_roles)


def audited(audit):
    return audit.record.call_args.args[0]


class TestRead:
    def test_returns_the_milestone_and_whether_the_person_may_edit_it(self, service, repo):
        view = service.read(a_context(), CODE)

        assert view == MilestoneView("Brief delivery (sample)", date(2026, 12, 1), True)
        repo.get_project.assert_called_once_with(CODE, lock=False)

    def test_a_project_without_milestone_reads_as_empty(self, service, repo):
        repo.get_project.return_value = a_project(next_milestone=None, next_milestone_on=None)

        assert service.read(a_context(), CODE) == MilestoneView(None, None, True)

    def test_without_authority_it_cannot_be_edited(self, service, project_roles):
        project_roles.roles_of.return_value = frozenset({ProjectRole.ARCHITECT})

        assert service.read(a_context(), CODE).can_edit is False

    @pytest.mark.parametrize("role", [Role.PARTNER, Role.DIRECTOR])
    def test_management_may_edit_without_a_project_function(self, service, project_roles, role):
        project_roles.roles_of.return_value = frozenset()

        assert service.read(a_context(role), CODE).can_edit is True

    def test_asks_the_roles_of_the_caller_in_that_project(self, service, project_roles):
        service.read(a_context(), CODE)

        project_roles.roles_of.assert_called_once_with("project-1", "demo-user")

    def test_an_unknown_project_is_raised(self, service, repo):
        repo.get_project.return_value = None

        with pytest.raises(ProjectNotFound):
            service.read(a_context(), CODE)

    def test_reading_writes_and_audits_nothing(self, service, repo, audit):
        service.read(a_context(), CODE)

        repo.set_next_milestone.assert_not_called()
        audit.record.assert_not_called()


class TestChange:
    def test_writes_the_validated_milestone_on_the_project(self, service, repo):
        result = service.change(a_context(), CODE, " Basic design (sample) ", "2027-01-15")

        repo.set_next_milestone.assert_called_once_with(
            "project-1", NextMilestone("Basic design (sample)", date(2027, 1, 15))
        )
        assert result.error is None
        assert result.view == MilestoneView("Basic design (sample)", date(2027, 1, 15), True)

    def test_locks_the_project_while_changing_it(self, service, repo):
        service.change(a_context(), CODE, "Review", "2027-01-15")

        repo.get_project.assert_called_once_with(CODE, lock=True)

    def test_audits_the_old_and_new_values(self, service, audit):
        service.change(a_context(), CODE, "Basic design (sample)", "2027-01-15")

        event = audited(audit)
        assert (event.entity, event.entity_id, event.action, event.outcome) == (
            "project",
            CODE,
            "set_next_milestone",
            Outcome.OK,
        )
        assert event.old_value == {"name": "Brief delivery (sample)", "due_on": "2026-12-01"}
        assert event.new_value == {"name": "Basic design (sample)", "due_on": "2027-01-15"}
        assert event.user_id == "demo-user"

    def test_audits_an_empty_previous_milestone_as_nulls(self, service, repo, audit):
        repo.get_project.return_value = a_project(next_milestone=None, next_milestone_on=None)

        service.change(a_context(), CODE, "Kick-off", "2027-01-15")

        assert audited(audit).old_value == {"name": None, "due_on": None}

    def test_a_past_date_is_saved_as_an_overdue_milestone(self, service, repo):
        result = service.change(a_context(), CODE, "Review", "2020-01-01")

        assert result.error is None
        assert repo.set_next_milestone.call_args.args[1].due_on == date(2020, 1, 1)

    @pytest.mark.parametrize("phase", range(8))
    def test_any_phase_may_change_it(self, service, repo, phase):
        repo.get_project.return_value = a_project(current_phase=phase)

        assert service.change(a_context(), CODE, "Review", "2027-01-15").error is None

    def test_a_paused_project_may_change_it(self, service, repo):
        repo.get_project.return_value = a_project(paused=True)

        assert service.change(a_context(), CODE, "Review", "2027-01-15").error is None

    def test_an_unknown_project_is_raised_without_audit(self, service, repo, audit):
        repo.get_project.return_value = None

        with pytest.raises(ProjectNotFound):
            service.change(a_context(), CODE, "Review", "2027-01-15")
        audit.record.assert_not_called()


class TestRejections:
    def test_without_authority_it_is_refused_and_audited(self, service, repo, audit, project_roles):
        project_roles.roles_of.return_value = frozenset({ProjectRole.TECHNICAL_LEAD})

        result = service.change(a_context(), CODE, "Review", "2027-01-15")

        assert isinstance(result.error, NoMilestoneAuthority)
        assert result.error.code == "no_authority"
        assert result.error.details() == {"allowed": ["Socio", "Director", "Director de proyecto"]}
        assert result.view is None
        repo.set_next_milestone.assert_not_called()
        event = audited(audit)
        assert (event.action, event.outcome, event.new_value) == (
            "set_next_milestone",
            Outcome.REJECTED,
            {"error": "no_authority"},
        )
        assert event.old_value == {"name": "Brief delivery (sample)", "due_on": "2026-12-01"}

    def test_authority_is_checked_before_the_fields(self, service, project_roles):
        project_roles.roles_of.return_value = frozenset()

        result = service.change(a_context(), CODE, "", "bad")

        assert isinstance(result.error, NoMilestoneAuthority)

    @pytest.mark.parametrize(
        ("name", "due_on", "field", "code"),
        [
            ("", "2027-01-15", "name", "required_field"),
            ("Review", "15/01/2027", "due_on", "invalid_field"),
            ("Review", None, "due_on", "required_field"),
        ],
    )
    def test_an_invalid_field_is_refused_and_audited(
        self, service, repo, audit, name, due_on, field, code
    ):
        result = service.change(a_context(), CODE, name, due_on)

        assert isinstance(result.error, MilestoneFieldError)
        assert (result.error.field, result.error.code) == (field, code)
        repo.set_next_milestone.assert_not_called()
        event = audited(audit)
        assert (event.outcome, event.new_value) == (Outcome.REJECTED, {"error": code})

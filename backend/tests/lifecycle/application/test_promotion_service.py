from datetime import datetime, timezone
from unittest.mock import create_autospec

import pytest

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.access.domain.project_roles import ProjectRole
from backend.app.audit.domain.event import Outcome
from backend.app.audit.domain.ports import AuditLog
from backend.app.lifecycle.application.promotion_service import PromotionService
from backend.app.lifecycle.domain.deliverable import ExitDeliverable
from backend.app.lifecycle.domain.errors import (
    ActionNotAllowed,
    IncompleteDeliverable,
    NoAuthority,
    NoNextPhase,
    ProjectDiscarded,
    ProjectNotFound,
    ProjectPaused,
    ReasonRequired,
)
from backend.app.lifecycle.domain.frozen_version import FrozenVersion
from backend.app.lifecycle.domain.ports import DeliverableValidator, LifecycleRepository
from backend.app.lifecycle.domain.project import Project
from backend.app.lifecycle.domain.promotion import Action, Promotion, PromotionOutcome
from backend.app.study.domain.context import RequestContext, Role

CODE = "PRY-EJ-001"
NOW = datetime(2026, 10, 24, 15, 0, tzinfo=timezone.utc)


def a_project(phase, paused=False):
    return Project(
        id="project-1",
        study_id="demo-study",
        code=CODE,
        name="House (sample)",
        current_phase=phase,
        paused=paused,
    )


def a_context(role=Role.PROJECT_DIRECTOR, qualifications=()):
    return RequestContext(
        study_id="demo-study",
        user_id="demo-user",
        role=role,
        qualifications=frozenset(qualifications),
    )


def a_deliverable(phase, **overrides):
    values = {
        "phase": phase,
        "content": {"titulo": "Brief (sample)"},
        "complete": True,
        "approved": True,
    }
    return ExitDeliverable(**{**values, **overrides})


def a_discard(reason="Below threshold", outcome=PromotionOutcome.OK, phase=0):
    return Promotion(
        study_id="demo-study",
        project_id="project-1",
        action=Action.DO_NOT_PURSUE,
        from_phase=phase,
        user_id="demo-user",
        reason=reason,
        outcome=outcome,
    )


@pytest.fixture
def repo():
    repo = create_autospec(LifecycleRepository, spec_set=True, instance=True)
    repo.get_project.return_value = a_project(phase=2)
    repo.get_deliverable.return_value = a_deliverable(phase=2)
    repo.next_version.return_value = 1
    repo.discarding_decision.return_value = None
    return repo


@pytest.fixture
def audit():
    return create_autospec(AuditLog, spec_set=True, instance=True)


@pytest.fixture
def validators():
    return {}


@pytest.fixture
def project_roles():
    """The caller directs the project by default: tests of refusals empty it."""
    reader = create_autospec(ProjectRoleReader, spec_set=True, instance=True)
    reader.roles_of.return_value = frozenset({ProjectRole.PROJECT_DIRECTOR})
    return reader


@pytest.fixture
def service(repo, audit, validators, project_roles):
    return PromotionService(repo, audit, validators, project_roles, clock=lambda: NOW)


def audited(audit):
    return audit.record.call_args.args[0]


class TestPromote:
    def test_moves_the_project_to_the_next_phase(self, service, repo):
        transition = service.promote(a_context(), CODE)

        repo.change_phase.assert_called_once_with("project-1", 3)
        assert (transition.ok, transition.previous_phase, transition.current_phase) == (True, 2, 3)

    def test_freezes_the_deliverable_as_the_next_version(self, service, repo):
        repo.next_version.return_value = 4

        transition = service.promote(a_context(), CODE)

        frozen = repo.freeze.call_args.args[0]
        assert isinstance(frozen, FrozenVersion)
        assert (frozen.phase, frozen.version, frozen.content, frozen.frozen_by) == (
            2,
            4,
            {"titulo": "Brief (sample)"},
            "demo-user",
        )
        assert transition.frozen_version == 4

    def test_records_the_promotion_and_opens_the_next_phase(self, service, repo):
        service.promote(a_context(), CODE)

        promotion = repo.record_promotion.call_args.args[0]
        assert isinstance(promotion, Promotion)
        assert (promotion.action, promotion.from_phase, promotion.to_phase) == (
            Action.PROMOTE,
            2,
            3,
        )
        repo.open_deliverable.assert_called_once_with("project-1", 3)

    def test_audits_who_what_and_the_version(self, service, audit):
        service.promote(a_context(), CODE)

        event = audited(audit)
        assert (event.entity, event.entity_id, event.action, event.user_id) == (
            "project",
            CODE,
            "promote",
            "demo-user",
        )
        assert (event.old_value, event.new_value, event.version, event.outcome) == (
            {"phase": 2},
            {"phase": 3},
            1,
            Outcome.OK,
        )

    def test_unknown_project_raises(self, service, repo):
        repo.get_project.return_value = None

        with pytest.raises(ProjectNotFound):
            service.promote(a_context(), CODE)

    def test_the_project_is_locked_for_the_whole_operation(self, service, repo):
        service.promote(a_context(), CODE)

        repo.get_project.assert_called_once_with(CODE)

    def test_a_paused_project_cannot_be_promoted(self, service, repo, audit):
        repo.get_project.return_value = a_project(phase=1, paused=True)

        # Authority is checked before the pause: the context must have it so that
        # the pause rule is the one that rejects.
        transition = service.promote(a_context(role=Role.PARTNER), CODE)

        assert transition.ok is False
        assert isinstance(transition.error, ProjectPaused)
        repo.change_phase.assert_not_called()
        repo.freeze.assert_not_called()
        repo.record_promotion.assert_not_called()
        (event,) = [c.args[0] for c in audit.record.call_args_list]
        assert (event.action, event.outcome, event.new_value) == (
            "promote",
            Outcome.REJECTED,
            {"error": "project_paused"},
        )


class TestPromoteRejected:
    def test_without_authority_names_who_can_and_changes_nothing(
        self, service, repo, project_roles
    ):
        project_roles.roles_of.return_value = frozenset()

        transition = service.promote(a_context(Role.ARCHITECT), CODE)

        assert transition.ok is False
        assert isinstance(transition.error, NoAuthority)
        assert transition.error.allowed == ["Director de proyecto"]
        repo.freeze.assert_not_called()
        repo.change_phase.assert_not_called()

    def test_the_project_function_of_the_phase_is_what_allows_it(
        self, service, repo, project_roles
    ):
        repo.get_project.return_value = a_project(phase=4)
        repo.get_deliverable.return_value = a_deliverable(phase=4)
        project_roles.roles_of.return_value = frozenset({ProjectRole.LICENSED_SIGNATORY})

        transition = service.promote(a_context(Role.ARCHITECT), CODE)

        assert transition.ok is True
        project_roles.roles_of.assert_called_once_with("project-1", "demo-user")

    def test_a_project_director_of_another_project_does_not_promote(
        self, service, repo, project_roles
    ):
        """The studio role is not enough: the function is held per project (RGB-4)."""
        project_roles.roles_of.return_value = frozenset()

        transition = service.promote(a_context(Role.PROJECT_DIRECTOR), CODE)

        assert isinstance(transition.error, NoAuthority)
        repo.change_phase.assert_not_called()

    def test_partner_and_director_do_not_inherit_the_late_phases(
        self, service, repo, project_roles
    ):
        project_roles.roles_of.return_value = frozenset()
        repo.get_project.return_value = a_project(phase=3)

        assert isinstance(service.promote(a_context(Role.PARTNER), CODE).error, NoAuthority)
        assert isinstance(service.promote(a_context(Role.DIRECTOR), CODE).error, NoAuthority)

    def test_partner_promotes_the_first_phases_without_a_project_function(
        self, service, repo, project_roles
    ):
        project_roles.roles_of.return_value = frozenset()
        repo.get_project.return_value = a_project(phase=1)
        repo.get_deliverable.return_value = a_deliverable(phase=1)

        assert service.promote(a_context(Role.PARTNER), CODE).ok is True

    @pytest.mark.parametrize(
        ("overrides", "missing"),
        [
            (
                {"complete": False, "approved": False},
                ["entregable de salida completo", "aprobación del entregable"],
            ),
            ({"approved": False}, ["aprobación del entregable"]),
        ],
    )
    def test_incomplete_deliverable_reports_what_is_missing(
        self, service, repo, overrides, missing
    ):
        repo.get_deliverable.return_value = a_deliverable(phase=2, **overrides)

        transition = service.promote(a_context(), CODE)

        assert isinstance(transition.error, IncompleteDeliverable)
        assert transition.error.missing == missing
        repo.freeze.assert_not_called()
        repo.change_phase.assert_not_called()

    def test_missing_deliverable_counts_as_incomplete(self, service, repo):
        repo.get_deliverable.return_value = None

        transition = service.promote(a_context(), CODE)

        assert transition.error.missing == ["entregable de salida"]

    def test_phase_validator_can_block_the_promotion(self, service, repo, validators):
        validator = create_autospec(DeliverableValidator, spec_set=True, instance=True)
        validator.validate.return_value = ["referencia catastral"]
        validators[2] = validator

        transition = service.promote(a_context(), CODE)

        assert transition.error.missing == ["referencia catastral"]

    def test_closing_phase_has_no_next_phase(self, service, repo, project_roles):
        repo.get_project.return_value = a_project(phase=7)
        project_roles.roles_of.return_value = frozenset({ProjectRole.SPONSOR})

        transition = service.promote(a_context(Role.ARCHITECT), CODE)

        assert isinstance(transition.error, NoNextPhase)

    def test_every_rejection_is_audited_with_its_reason(self, service, audit, project_roles):
        project_roles.roles_of.return_value = frozenset()
        service.promote(a_context(Role.ARCHITECT), CODE)

        event = audited(audit)
        assert (event.action, event.outcome, event.new_value) == (
            "promote",
            Outcome.REJECTED,
            {"error": "no_authority"},
        )

    def test_a_rejection_does_not_record_a_promotion(self, service, repo, project_roles):
        project_roles.roles_of.return_value = frozenset()
        service.promote(a_context(Role.ARCHITECT), CODE)

        repo.record_promotion.assert_not_called()


class TestDiscardedOpportunity:
    """RGB-16 audit fix: a project the studio decided not to pursue cannot be promoted."""

    def test_a_discarded_opportunity_cannot_be_promoted(self, service, repo, audit):
        repo.get_project.return_value = a_project(phase=0)
        repo.discarding_decision.return_value = a_discard("Budget too low")

        transition = service.promote(a_context(Role.PARTNER), CODE)

        assert transition.ok is False
        assert isinstance(transition.error, ProjectDiscarded)
        assert "Budget too low" in transition.error.message
        repo.freeze.assert_not_called()
        repo.record_promotion.assert_not_called()
        repo.change_phase.assert_not_called()
        (event,) = [c.args[0] for c in audit.record.call_args_list]
        assert (event.action, event.outcome, event.new_value) == (
            "promote",
            Outcome.REJECTED,
            {"error": "project_discarded"},
        )

    def test_check_promotable_reports_the_discard_without_writing_or_auditing(
        self, service, repo, audit
    ):
        repo.get_project.return_value = a_project(phase=0)
        repo.discarding_decision.return_value = a_discard("Out of scope")

        error = service.check_promotable(a_context(Role.PARTNER), CODE)

        assert isinstance(error, ProjectDiscarded)
        assert "Out of scope" in error.message
        repo.freeze.assert_not_called()
        repo.change_phase.assert_not_called()
        repo.record_promotion.assert_not_called()
        audit.record.assert_not_called()

    def test_a_rejected_discard_attempt_does_not_block(self, service, repo):
        repo.get_project.return_value = a_project(phase=0)
        repo.get_deliverable.return_value = a_deliverable(phase=0)
        repo.discarding_decision.return_value = a_discard(outcome=PromotionOutcome.REJECTED)

        assert service.promote(a_context(Role.PARTNER), CODE).ok is True

    def test_an_old_discard_of_a_promoted_project_does_not_block_later_phases(self, service, repo):
        repo.discarding_decision.return_value = a_discard()

        assert service.promote(a_context(), CODE).ok is True


class TestRecordedAt:
    """RGB-11 (C): every recorded decision carries the instant the service's clock gives."""

    def test_the_promotion_records_when_it_happened(self, service, repo):
        service.promote(a_context(), CODE)

        assert repo.record_promotion.call_args.args[0].recorded_at == NOW

    def test_the_hold_records_when_it_happened(self, service, repo):
        service.hold(a_context(), CODE, "Missing topographic survey")

        assert repo.record_promotion.call_args.args[0].recorded_at == NOW

    def test_the_do_not_pursue_decision_records_when_it_happened(self, service, repo):
        repo.get_project.return_value = a_project(phase=0)

        service.do_not_pursue(a_context(Role.PARTNER), CODE, "Below threshold")

        assert repo.record_promotion.call_args.args[0].recorded_at == NOW

    def test_the_default_clock_is_utc_now(self, repo, audit, validators, project_roles):
        service = PromotionService(repo, audit, validators, project_roles)

        service.promote(a_context(), CODE)

        recorded_at = repo.record_promotion.call_args.args[0].recorded_at
        assert recorded_at.tzinfo is not None
        assert recorded_at.utcoffset().total_seconds() == 0


class TestHold:
    def test_records_the_hold_with_its_reason_and_keeps_the_phase(self, service, repo, audit):
        transition = service.hold(a_context(), CODE, "Missing topographic survey")

        promotion = repo.record_promotion.call_args.args[0]
        assert (promotion.action, promotion.from_phase, promotion.to_phase, promotion.reason) == (
            Action.HOLD,
            2,
            None,
            "Missing topographic survey",
        )
        repo.change_phase.assert_not_called()
        assert (transition.ok, transition.current_phase) == (True, 2)
        assert audited(audit).new_value == {"phase": 2, "reason": "Missing topographic survey"}

    @pytest.mark.parametrize("reason", [None, "", "   "])
    def test_requires_a_reason(self, service, repo, reason):
        transition = service.hold(a_context(), CODE, reason)

        assert isinstance(transition.error, ReasonRequired)
        repo.record_promotion.assert_not_called()

    def test_requires_authority_in_the_current_phase(self, service, project_roles):
        project_roles.roles_of.return_value = frozenset()
        transition = service.hold(a_context(Role.ARCHITECT), CODE, "reason")

        assert isinstance(transition.error, NoAuthority)


class TestDoNotPursue:
    def test_records_the_decision_from_the_opportunity_phase(self, service, repo):
        repo.get_project.return_value = a_project(phase=0)

        transition = service.do_not_pursue(a_context(Role.PARTNER), CODE, "Below threshold")

        promotion = repo.record_promotion.call_args.args[0]
        assert (promotion.action, promotion.from_phase, promotion.reason) == (
            Action.DO_NOT_PURSUE,
            0,
            "Below threshold",
        )
        assert transition.ok is True

    @pytest.mark.parametrize("phase", [1, 3, 7])
    def test_is_not_allowed_after_the_opportunity_phase(self, service, repo, phase):
        repo.get_project.return_value = a_project(phase=phase)

        transition = service.do_not_pursue(a_context(Role.PARTNER), CODE, "reason")

        assert isinstance(transition.error, ActionNotAllowed)
        repo.record_promotion.assert_not_called()

    def test_requires_a_reason(self, service, repo):
        repo.get_project.return_value = a_project(phase=0)

        transition = service.do_not_pursue(a_context(Role.PARTNER), CODE, " ")

        assert isinstance(transition.error, ReasonRequired)

    def test_requires_authority(self, service, repo):
        repo.get_project.return_value = a_project(phase=0)

        transition = service.do_not_pursue(a_context(Role.ARCHITECT), CODE, "reason")

        assert transition.error.allowed == ["Socio", "Director"]

"""Application tests of the municipal procedure (RGB-37) with simulated ports.

Verifies permissions, phases, pauses, transitions, audits and rejections of every use case.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timezone
from unittest.mock import create_autospec

import pytest
from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.access.domain.project_roles import ProjectRole
from backend.app.audit.domain.event import Outcome
from backend.app.audit.domain.ports import AuditLog
from backend.app.municipal.application.correct_requirement import CorrectRequirement
from backend.app.municipal.application.get_municipal_procedure import GetMunicipalProcedure
from backend.app.municipal.application.grant_license import GrantLicense
from backend.app.municipal.application.present_procedure import PresentProcedure
from backend.app.municipal.application.register_requirement import RegisterRequirement
from backend.app.municipal.application.toggle_requirement_task import ToggleRequirementTask
from backend.app.municipal.domain.errors import (
    AlreadyPresented,
    Forbidden,
    InvalidField,
    InvalidTransition,
    IssuedDeliverableMissing,
    NotInPhaseFour,
    PendingTasks,
    ProcedureNotFound,
    ProjectNotFound,
    ProjectPaused,
    RequirementNotFound,
    TaskNotFound,
)
from backend.app.municipal.domain.ports import MunicipalRepository
from backend.app.municipal.domain.procedure import MunicipalStatus, RequirementStatus
from backend.app.study.domain.context import Role
from backend.app.timing.domain.ports import PauseRepository
from backend.app.timing.domain.time_tracking import PauseReason
from backend.tests.municipal.application.support import (
    CODE,
    CONDITIONS,
    DESCRIPTION,
    DUE,
    EDITOR,
    EXPECT_DATA,
    EXPECTED,
    GRANT_DATA,
    ISSUED,
    NOW,
    PROJECT,
    RECEIVED,
    REQUIREMENT_DATA,
    TODAY,
    a_context,
    a_pause,
    a_procedure,
    a_requirement,
)


@pytest.fixture
def repo():
    repository = create_autospec(MunicipalRepository, spec_set=True, instance=True)
    repository.get_project.return_value = PROJECT
    repository.get.return_value = None
    repository.add.side_effect = lambda project_id, procedure: replace(
        procedure, id="procedure-1", project_id=project_id
    )
    repository.add_requirement.side_effect = lambda procedure_id, requirement: replace(
        requirement,
        id="requirement-1",
        tasks=tuple(
            replace(task, id=f"task-{index}")
            for index, task in enumerate(requirement.tasks, start=1)
        ),
    )
    repository.get_issued_deliverable.return_value = ISSUED
    repository.open_correction.return_value = ISSUED.version + 1
    return repository


@pytest.fixture
def pauses():
    repository = create_autospec(PauseRepository, spec_set=True, instance=True)
    repository.get_open_pause.return_value = None
    repository.add.side_effect = lambda new: a_pause(
        id="pause-1",
        project_id=new.project_id,
        phase=new.phase,
        reason=new.reason,
        started_on=new.started_on,
        expected_resumption=new.expected_resumption,
        opened_by=new.opened_by,
    )
    repository.close.side_effect = lambda pause_id, resumed_on, closed_by: a_pause(
        id=pause_id, resumed_on=resumed_on, closed_by=closed_by
    )
    return repository


@pytest.fixture
def roles():
    reader = create_autospec(ProjectRoleReader, spec_set=True, instance=True)
    reader.roles_of.return_value = EDITOR
    return reader


@pytest.fixture
def audit_log():
    return create_autospec(AuditLog, spec_set=True, instance=True)


def events(audit_log):
    return [call.args[0] for call in audit_log.record.call_args_list]


def rejected(audit_log):
    return [event for event in events(audit_log) if event.outcome is Outcome.REJECTED]


class TestGet:
    def test_reads_the_procedure_with_the_permissions_of_an_editor(self, repo, roles, pauses):
        procedure = a_procedure(
            MunicipalStatus.CORRECTED, 3, requirements=[a_requirement(RequirementStatus.CORRECTED)]
        )
        repo.get.return_value = procedure

        view = GetMunicipalProcedure(repo, roles, pauses).read(a_context(), CODE)

        assert view.procedure == procedure
        assert view.permissions.can_edit_project is True
        assert view.permissions.actions == ("require", "grant")
        repo.get_project.assert_called_once_with(CODE)
        roles.roles_of.assert_called_once_with("project-1", "demo-user")

    def test_without_edition_actions_are_empty(self, repo, roles, pauses):
        repo.get.return_value = a_procedure()
        roles.roles_of.return_value = frozenset()

        view = GetMunicipalProcedure(repo, roles, pauses).read(a_context(), CODE)

        assert view.procedure.status is MunicipalStatus.PRESENTED
        assert view.permissions.can_edit_project is False
        assert view.permissions.actions == ()

    def test_an_unknown_project_raises(self, repo, roles, pauses):
        repo.get_project.return_value = None

        with pytest.raises(ProjectNotFound):
            GetMunicipalProcedure(repo, roles, pauses).read(a_context(), CODE)

    def test_without_presented_procedure_returns_none(self, repo, roles, pauses):
        assert GetMunicipalProcedure(repo, roles, pauses).read(a_context(), CODE) is None

    def test_an_editor_in_phase_four_can_present_when_there_is_no_procedure(
        self, repo, roles, pauses
    ):
        assert GetMunicipalProcedure(repo, roles, pauses).can_present(a_context(), CODE) is True
        repo.get_project.assert_called_once_with(CODE)
        roles.roles_of.assert_called_once_with("project-1", "demo-user")

    def test_cannot_present_twice(self, repo, roles, pauses):
        repo.get.return_value = a_procedure()

        assert GetMunicipalProcedure(repo, roles, pauses).can_present(a_context(), CODE) is False

    def test_cannot_present_without_edition(self, repo, roles, pauses):
        roles.roles_of.return_value = frozenset()

        assert GetMunicipalProcedure(repo, roles, pauses).can_present(a_context(), CODE) is False

    def test_cannot_present_outside_phase_four(self, repo, roles, pauses):
        repo.get_project.return_value = replace(PROJECT, current_phase=3)

        assert GetMunicipalProcedure(repo, roles, pauses).can_present(a_context(), CODE) is False

    def test_can_present_of_an_unknown_project_raises(self, repo, roles, pauses):
        repo.get_project.return_value = None

        with pytest.raises(ProjectNotFound):
            GetMunicipalProcedure(repo, roles, pauses).can_present(a_context(), CODE)

    def test_while_waiting_the_view_carries_the_expected_answer(self, repo, roles, pauses):
        repo.get.return_value = a_procedure(MunicipalStatus.PRESENTED, 1)
        pauses.get_open_pause.return_value = a_pause()

        view = GetMunicipalProcedure(repo, roles, pauses).read(a_context(), CODE)

        assert view.expected_answer == EXPECTED
        pauses.get_open_pause.assert_called_once_with("project-1")

    @pytest.mark.parametrize(
        ("status", "reason"),
        [
            (MunicipalStatus.PRESENTED, PauseReason.CLIENT_WAIT),
            (MunicipalStatus.REQUIREMENT, PauseReason.AUTHORITY_WAIT),
            (MunicipalStatus.GRANTED, PauseReason.AUTHORITY_WAIT),
        ],
    )
    def test_without_an_authority_wait_there_is_no_expected_answer(
        self, repo, roles, pauses, status, reason
    ):
        repo.get.return_value = a_procedure(status, 2)
        pauses.get_open_pause.return_value = a_pause(reason)

        view = GetMunicipalProcedure(repo, roles, pauses).read(a_context(), CODE)

        assert view.expected_answer is None

    def test_without_an_open_pause_there_is_no_expected_answer(self, repo, roles, pauses):
        repo.get.return_value = a_procedure(MunicipalStatus.CORRECTED, 3)

        view = GetMunicipalProcedure(repo, roles, pauses).read(a_context(), CODE)

        assert view.expected_answer is None


class TestPresent:
    def test_an_editor_presents_opens_the_authority_wait_and_audits(
        self, repo, pauses, roles, audit_log
    ):
        result = PresentProcedure(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
            a_context(), CODE, EXPECT_DATA
        )

        assert result.error is None
        procedure = result.procedure.procedure
        assert (procedure.id, procedure.status, procedure.presented_on, procedure.version) == (
            "procedure-1",
            MunicipalStatus.PRESENTED,
            TODAY,
            1,
        )
        assert result.procedure.permissions.actions == ("require", "grant")
        assert repo.add.call_args.args[0] == "project-1"
        new_pause = pauses.add.call_args.args[0]
        assert (
            new_pause.study_id,
            new_pause.project_id,
            new_pause.phase,
            new_pause.reason,
            new_pause.started_on,
            new_pause.expected_resumption,
            new_pause.opened_by,
        ) == (
            "study-1",
            "project-1",
            4,
            PauseReason.AUTHORITY_WAIT,
            TODAY,
            EXPECTED,
            "demo-user",
        )
        pauses.set_paused.assert_called_once_with("project-1", True)
        (event,) = events(audit_log)
        assert (
            event.study_id,
            event.user_id,
            event.entity,
            event.entity_id,
            event.action,
            event.version,
            event.outcome,
        ) == (
            "study-1",
            "demo-user",
            "municipal_procedure",
            "procedure-1",
            "present",
            1,
            Outcome.OK,
        )
        assert event.new_value["status"] == "presented"
        assert event.new_value["presented_on"] == TODAY.isoformat()
        assert event.new_value["pause"]["reason"] == "authority_wait"
        assert event.new_value["pause"]["expected_resumption"] == EXPECTED.isoformat()

    def test_unknown_project_raises(self, repo, pauses, roles, audit_log):
        repo.get_project.return_value = None

        with pytest.raises(ProjectNotFound):
            PresentProcedure(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
                a_context(), CODE, EXPECT_DATA
            )

    def test_without_edition_is_forbidden_and_audited(self, repo, pauses, roles, audit_log):
        roles.roles_of.return_value = frozenset()

        result = PresentProcedure(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
            a_context(Role.ARCHITECT), CODE, EXPECT_DATA
        )

        assert isinstance(result.error, Forbidden)
        repo.add.assert_not_called()
        pauses.add.assert_not_called()
        (event,) = rejected(audit_log)
        assert (event.action, event.new_value) == ("present", {"error": "forbidden"})

    @pytest.mark.parametrize("phase", [0, 3, 5, 7])
    def test_only_phase_four_presents(self, repo, pauses, roles, audit_log, phase):
        repo.get_project.return_value = replace(PROJECT, current_phase=phase)

        result = PresentProcedure(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
            a_context(), CODE, EXPECT_DATA
        )

        assert isinstance(result.error, NotInPhaseFour)
        repo.add.assert_not_called()
        (event,) = rejected(audit_log)
        assert event.new_value == {"error": "not_in_phase_four"}

    def test_a_second_presentation_is_409_already_presented(self, repo, pauses, roles, audit_log):
        existing = a_procedure(MunicipalStatus.REQUIREMENT, 2)
        repo.get.return_value = existing

        result = PresentProcedure(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
            a_context(), CODE, EXPECT_DATA
        )

        assert isinstance(result.error, AlreadyPresented)
        repo.add.assert_not_called()
        (event,) = rejected(audit_log)
        assert (event.entity_id, event.old_value) == (
            "procedure-1",
            {"status": "requirement", "version": 2},
        )

    @pytest.mark.parametrize(
        ("data", "field"),
        [
            (None, "fields"),
            ([], "fields"),
            ({}, "expected_resumption"),
            ({"expected_resumption": "2026-12-15"}, "expected_resumption"),
            ({"expected_resumption": "bad"}, "expected_resumption"),
        ],
    )
    def test_invalid_expected_date_is_422_and_audited(
        self, repo, pauses, roles, audit_log, data, field
    ):
        result = PresentProcedure(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
            a_context(), CODE, data
        )

        assert isinstance(result.error, InvalidField)
        assert result.error.field == field
        repo.add.assert_not_called()
        assert rejected(audit_log)[0].new_value == {"error": "invalid_field"}

    @pytest.mark.parametrize("reason", [PauseReason.AUTHORITY_WAIT, PauseReason.CLIENT_WAIT])
    def test_an_existing_open_pause_blocks_presenting(self, repo, pauses, roles, audit_log, reason):
        pauses.get_open_pause.return_value = a_pause(reason=reason)

        result = PresentProcedure(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
            a_context(), CODE, EXPECT_DATA
        )

        assert isinstance(result.error, ProjectPaused)
        repo.add.assert_not_called()
        pauses.add.assert_not_called()
        assert rejected(audit_log)[0].new_value == {"error": "project_paused"}


class TestRegisterRequirement:
    @pytest.mark.parametrize(
        ("status", "version"), [(MunicipalStatus.PRESENTED, 1), (MunicipalStatus.CORRECTED, 3)]
    )
    def test_registers_requirement_opens_correction_and_closes_authority_wait(
        self, repo, pauses, roles, audit_log, status, version
    ):
        procedure = a_procedure(status, version)
        repo.get.return_value = procedure
        pauses.get_open_pause.return_value = a_pause()

        result = RegisterRequirement(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
            a_context(), CODE, REQUIREMENT_DATA
        )

        assert result.error is None
        updated = result.procedure.procedure
        requirement = updated.requirements[0]
        assert (updated.status, updated.version) == (MunicipalStatus.REQUIREMENT, version + 1)
        assert (
            requirement.id,
            requirement.description,
            requirement.received_on,
            requirement.due_on,
            requirement.status,
            requirement.issued_deliverable_id,
            requirement.issued_version,
            requirement.correction_deliverable_id,
            requirement.correction_version,
        ) == (
            "requirement-1",
            DESCRIPTION,
            RECEIVED,
            DUE,
            RequirementStatus.OPEN,
            ISSUED.id,
            ISSUED.version,
            ISSUED.id,
            ISSUED.version + 1,
        )
        assert [t.id for t in requirement.tasks] == ["task-1", "task-2"]
        repo.get_issued_deliverable.assert_called_once_with("project-1", None)
        repo.open_correction.assert_called_once_with("project-1", ISSUED.id, "demo-user", NOW)
        repo.save.assert_called_once_with(updated)
        pauses.close.assert_called_once_with("pause-1", TODAY, "demo-user")
        pauses.set_paused.assert_called_once_with("project-1", False)
        municipality_event, deliverable_event = events(audit_log)
        assert (
            municipality_event.entity,
            municipality_event.action,
            municipality_event.version,
            municipality_event.outcome,
        ) == ("municipal_procedure", "require", version + 1, Outcome.OK)
        assert municipality_event.old_value == {
            "status": status.value,
            "version": version,
        }
        assert municipality_event.new_value["requirement"]["id"] == "requirement-1"
        assert municipality_event.new_value["closed_pause"]["id"] == "pause-1"
        assert (
            deliverable_event.entity,
            deliverable_event.entity_id,
            deliverable_event.action,
            deliverable_event.version,
        ) == ("deliverable", ISSUED.id, "correct", ISSUED.version + 1)
        assert deliverable_event.old_value == {
            "status": "issued",
            "version": ISSUED.version,
        }
        assert deliverable_event.new_value == {
            "status": "corrected",
            "version": ISSUED.version + 1,
            "requirement_id": "requirement-1",
        }

    def test_an_open_pause_of_another_reason_is_left_untouched(
        self, repo, pauses, roles, audit_log
    ):
        repo.get.return_value = a_procedure(MunicipalStatus.PRESENTED, 1)
        pauses.get_open_pause.return_value = a_pause(reason=PauseReason.CLIENT_WAIT)

        result = RegisterRequirement(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
            a_context(), CODE, REQUIREMENT_DATA
        )

        assert result.error is None
        pauses.close.assert_not_called()
        pauses.set_paused.assert_not_called()
        assert "closed_pause" not in events(audit_log)[0].new_value

    def test_an_explicit_issued_deliverable_is_requested(self, repo, pauses, roles, audit_log):
        repo.get.return_value = a_procedure()
        data = {**REQUIREMENT_DATA, "deliverable_id": " deliverable-9 "}

        RegisterRequirement(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
            a_context(), CODE, data
        )

        repo.get_issued_deliverable.assert_called_once_with("project-1", "deliverable-9")

    def test_without_an_issued_deliverable_it_is_409_and_audited(
        self, repo, pauses, roles, audit_log
    ):
        repo.get.return_value = a_procedure()
        repo.get_issued_deliverable.return_value = None

        result = RegisterRequirement(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
            a_context(), CODE, REQUIREMENT_DATA
        )

        assert isinstance(result.error, IssuedDeliverableMissing)
        repo.open_correction.assert_not_called()
        repo.add_requirement.assert_not_called()
        assert rejected(audit_log)[0].new_value == {"error": "issued_deliverable_missing"}

    def test_a_missing_project_raises(self, repo, pauses, roles, audit_log):
        repo.get_project.return_value = None

        with pytest.raises(ProjectNotFound):
            RegisterRequirement(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
                a_context(), CODE, REQUIREMENT_DATA
            )

    def test_missing_procedure_is_404(self, repo, pauses, roles, audit_log):
        with pytest.raises(ProcedureNotFound):
            RegisterRequirement(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
                a_context(), CODE, REQUIREMENT_DATA
            )

    def test_without_edition_is_forbidden(self, repo, pauses, roles, audit_log):
        repo.get.return_value = a_procedure()
        roles.roles_of.return_value = frozenset({ProjectRole.LICENSED_SIGNATORY})

        result = RegisterRequirement(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
            a_context(), CODE, REQUIREMENT_DATA
        )

        assert isinstance(result.error, Forbidden)
        repo.open_correction.assert_not_called()
        assert rejected(audit_log)[0].new_value == {"error": "forbidden"}

    def test_not_in_phase_four_is_rejected(self, repo, pauses, roles, audit_log):
        repo.get.return_value = a_procedure()
        repo.get_project.return_value = replace(PROJECT, current_phase=3)

        result = RegisterRequirement(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
            a_context(), CODE, REQUIREMENT_DATA
        )

        assert isinstance(result.error, NotInPhaseFour)
        repo.get_issued_deliverable.assert_not_called()

    @pytest.mark.parametrize("status", [MunicipalStatus.REQUIREMENT, MunicipalStatus.GRANTED])
    def test_invalid_transition_is_409_and_audited(self, repo, pauses, roles, audit_log, status):
        repo.get.return_value = a_procedure(status)

        result = RegisterRequirement(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
            a_context(), CODE, REQUIREMENT_DATA
        )

        assert isinstance(result.error, InvalidTransition)
        repo.get_issued_deliverable.assert_not_called()
        assert rejected(audit_log)[0].new_value == {"error": "invalid_transition"}

    @pytest.mark.parametrize(
        "data",
        [
            None,
            {**REQUIREMENT_DATA, "description": " "},
            {**REQUIREMENT_DATA, "received_on": "2026-12-24", "due_on": "2026-12-10"},
            {**REQUIREMENT_DATA, "tasks": []},
            {**REQUIREMENT_DATA, "deliverable_id": " "},
        ],
    )
    def test_invalid_fields_are_422_and_audited(self, repo, pauses, roles, audit_log, data):
        repo.get.return_value = a_procedure()

        result = RegisterRequirement(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
            a_context(), CODE, data
        )

        assert isinstance(result.error, InvalidField)
        repo.get_issued_deliverable.assert_not_called()
        repo.open_correction.assert_not_called()
        assert rejected(audit_log)[0].new_value == {"error": "invalid_field"}

    def test_the_rejection_detail_names_the_invalid_field(self, repo, pauses, roles, audit_log):
        repo.get.return_value = a_procedure()

        result = RegisterRequirement(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
            a_context(), CODE, {**REQUIREMENT_DATA, "tasks": []}
        )

        assert result.error.details() == {"field": "tasks"}


class TestToggleRequirementTask:
    def test_toggles_a_task_and_audits_the_version(self, repo, roles, audit_log):
        requirement = a_requirement()
        procedure = a_procedure(MunicipalStatus.REQUIREMENT, 2, requirements=[requirement])
        repo.get.return_value = procedure

        result = ToggleRequirementTask(repo, roles, audit_log).execute(
            a_context(), CODE, requirement.id, "task-1", {"done": True}
        )

        assert result.error is None
        updated = result.procedure.procedure
        assert updated.version == 3
        assert updated.requirements[0].tasks[0].done is True
        assert updated.requirements[0].tasks[1].done is False
        assert updated.requirements[0].version == 2
        saved_task = repo.save_task.call_args.args[1]
        assert (saved_task.id, saved_task.done) == ("task-1", True)
        repo.save_requirement.assert_called_once_with(updated.requirements[0])
        repo.save.assert_called_once_with(updated)
        (event,) = events(audit_log)
        assert (event.entity, event.entity_id, event.action, event.version) == (
            "municipal_procedure",
            "procedure-1",
            "update_task",
            3,
        )
        assert event.old_value == {
            "requirement_id": "requirement-1",
            "task_id": "task-1",
            "done": False,
            "version": 2,
        }
        assert event.new_value == {
            "requirement_id": "requirement-1",
            "task_id": "task-1",
            "done": True,
            "version": 3,
        }

    def test_unknown_project_raises(self, repo, roles, audit_log):
        repo.get_project.return_value = None
        with pytest.raises(ProjectNotFound):
            ToggleRequirementTask(repo, roles, audit_log).execute(
                a_context(), CODE, "requirement-1", "task-1", {"done": True}
            )

    def test_missing_procedure_is_404(self, repo, roles, audit_log):
        with pytest.raises(ProcedureNotFound):
            ToggleRequirementTask(repo, roles, audit_log).execute(
                a_context(), CODE, "requirement-1", "task-1", {"done": True}
            )

    def test_unknown_requirement_and_task_are_404(self, repo, roles, audit_log):
        procedure = a_procedure(MunicipalStatus.REQUIREMENT, 2, requirements=[a_requirement()])
        repo.get.return_value = procedure
        use_case = ToggleRequirementTask(repo, roles, audit_log)

        with pytest.raises(RequirementNotFound):
            use_case.execute(a_context(), CODE, "other", "task-1", {"done": True})
        with pytest.raises(TaskNotFound):
            use_case.execute(a_context(), CODE, "requirement-1", "other", {"done": True})
        assert events(audit_log) == []

    def test_without_edition_is_forbidden_and_audited(self, repo, roles, audit_log):
        repo.get.return_value = a_procedure(
            MunicipalStatus.REQUIREMENT, 2, requirements=[a_requirement()]
        )
        roles.roles_of.return_value = frozenset()

        result = ToggleRequirementTask(repo, roles, audit_log).execute(
            a_context(), CODE, "requirement-1", "task-1", {"done": True}
        )

        assert isinstance(result.error, Forbidden)
        repo.save.assert_not_called()
        assert rejected(audit_log)[0].new_value == {"error": "forbidden"}

    def test_invalid_transition_is_409_and_audited(self, repo, roles, audit_log):
        repo.get.return_value = a_procedure(MunicipalStatus.PRESENTED, 1)

        result = ToggleRequirementTask(repo, roles, audit_log).execute(
            a_context(), CODE, "requirement-1", "task-1", {"done": True}
        )

        assert isinstance(result.error, InvalidTransition)
        assert rejected(audit_log)[0].new_value == {"error": "invalid_transition"}

    @pytest.mark.parametrize("data", [None, {}, {"done": "yes"}])
    def test_invalid_done_is_422_and_audited(self, repo, roles, audit_log, data):
        repo.get.return_value = a_procedure(
            MunicipalStatus.REQUIREMENT, 2, requirements=[a_requirement()]
        )

        result = ToggleRequirementTask(repo, roles, audit_log).execute(
            a_context(), CODE, "requirement-1", "task-1", data
        )

        assert isinstance(result.error, InvalidField)
        assert rejected(audit_log)[0].new_value == {"error": "invalid_field"}


class TestCorrectRequirement:
    def test_corrects_opens_the_authority_wait_and_audits(self, repo, pauses, roles, audit_log):
        requirement = a_requirement(done=True)
        procedure = a_procedure(MunicipalStatus.REQUIREMENT, 2, requirements=[requirement])
        repo.get.return_value = procedure

        result = CorrectRequirement(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
            a_context(), CODE, "requirement-1", EXPECT_DATA
        )

        assert result.error is None
        corrected = result.procedure.procedure
        assert corrected.status is MunicipalStatus.CORRECTED
        assert corrected.version == 3
        assert corrected.requirements[0].status is RequirementStatus.CORRECTED
        assert corrected.requirements[0].completed_on == TODAY
        assert corrected.requirements[0].version == 2
        assert result.procedure.expected_answer == EXPECTED
        saved_requirement = repo.save_requirement.call_args.args[0]
        assert saved_requirement.status is RequirementStatus.CORRECTED
        repo.save.assert_called_once_with(corrected)
        new_pause = pauses.add.call_args.args[0]
        assert (
            new_pause.reason,
            new_pause.started_on,
            new_pause.expected_resumption,
            new_pause.opened_by,
        ) == (PauseReason.AUTHORITY_WAIT, TODAY, EXPECTED, "demo-user")
        pauses.set_paused.assert_called_once_with("project-1", True)
        (event,) = events(audit_log)
        assert (event.action, event.version, event.outcome) == ("correct", 3, Outcome.OK)
        assert event.new_value["status"] == "corrected"
        assert event.new_value["requirement_id"] == "requirement-1"
        assert event.new_value["completed_on"] == TODAY.isoformat()
        assert event.new_value["pause"]["reason"] == "authority_wait"

    @pytest.mark.parametrize(("done", "pending"), [(False, 2)])
    def test_pending_tasks_are_409_and_audited(self, repo, pauses, roles, audit_log, done, pending):
        requirement = a_requirement(done=done)
        repo.get.return_value = a_procedure(
            MunicipalStatus.REQUIREMENT, 2, requirements=[requirement]
        )

        result = CorrectRequirement(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
            a_context(), CODE, "requirement-1", EXPECT_DATA
        )

        assert isinstance(result.error, PendingTasks)
        assert result.error.details() == {"pending": pending}
        repo.save.assert_not_called()
        pauses.add.assert_not_called()
        assert rejected(audit_log)[0].new_value == {"error": "pending_tasks"}

    @pytest.mark.parametrize(
        "status", [MunicipalStatus.PRESENTED, MunicipalStatus.CORRECTED, MunicipalStatus.GRANTED]
    )
    def test_invalid_transition_is_409_and_audited(self, repo, pauses, roles, audit_log, status):
        repo.get.return_value = a_procedure(status, 1)

        result = CorrectRequirement(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
            a_context(), CODE, "requirement-1", EXPECT_DATA
        )

        assert isinstance(result.error, InvalidTransition)
        assert rejected(audit_log)[0].new_value == {"error": "invalid_transition"}

    def test_unknown_requirement_is_404(self, repo, pauses, roles, audit_log):
        repo.get.return_value = a_procedure(
            MunicipalStatus.REQUIREMENT, 2, requirements=[a_requirement(done=True)]
        )

        with pytest.raises(RequirementNotFound):
            CorrectRequirement(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
                a_context(), CODE, "other", EXPECT_DATA
            )

    @pytest.mark.parametrize("data", [None, {}, {"expected_resumption": "2026-12-15"}])
    def test_invalid_expected_date_is_422_and_audited(self, repo, pauses, roles, audit_log, data):
        repo.get.return_value = a_procedure(
            MunicipalStatus.REQUIREMENT, 2, requirements=[a_requirement(done=True)]
        )

        result = CorrectRequirement(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
            a_context(), CODE, "requirement-1", data
        )

        assert isinstance(result.error, InvalidField)
        repo.save.assert_not_called()
        pauses.add.assert_not_called()
        assert rejected(audit_log)[0].new_value == {"error": "invalid_field"}

    def test_any_open_pause_blocks_correcting(self, repo, pauses, roles, audit_log):
        repo.get.return_value = a_procedure(
            MunicipalStatus.REQUIREMENT, 2, requirements=[a_requirement(done=True)]
        )
        pauses.get_open_pause.return_value = a_pause(reason=PauseReason.CLIENT_WAIT)

        result = CorrectRequirement(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
            a_context(), CODE, "requirement-1", EXPECT_DATA
        )

        assert isinstance(result.error, ProjectPaused)
        repo.save.assert_not_called()
        pauses.add.assert_not_called()

    def test_without_edition_is_forbidden(self, repo, pauses, roles, audit_log):
        repo.get.return_value = a_procedure(
            MunicipalStatus.REQUIREMENT, 2, requirements=[a_requirement(done=True)]
        )
        roles.roles_of.return_value = frozenset({ProjectRole.LICENSED_SIGNATORY})

        result = CorrectRequirement(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
            a_context(Role.ADMINISTRATION), CODE, "requirement-1", EXPECT_DATA
        )

        assert isinstance(result.error, Forbidden)


class TestGrantLicense:
    @pytest.mark.parametrize("status", [MunicipalStatus.PRESENTED, MunicipalStatus.CORRECTED])
    def test_grants_with_conditions_closes_authority_wait_and_audits(
        self, repo, pauses, roles, audit_log, status
    ):
        repo.get.return_value = a_procedure(status, 2)
        pauses.get_open_pause.return_value = a_pause()

        result = GrantLicense(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
            a_context(), CODE, GRANT_DATA
        )

        assert result.error is None
        granted = result.procedure.procedure
        assert (granted.status, granted.granted_on, granted.version) == (
            MunicipalStatus.GRANTED,
            TODAY,
            3,
        )
        assert granted.license_conditions == tuple(CONDITIONS)
        assert result.procedure.permissions.actions == ()
        repo.save.assert_called_once_with(granted)
        pauses.close.assert_called_once_with("pause-1", TODAY, "demo-user")
        pauses.set_paused.assert_called_once_with("project-1", False)
        (event,) = events(audit_log)
        assert (event.action, event.version, event.outcome) == ("grant", 3, Outcome.OK)
        assert event.new_value["granted_on"] == TODAY.isoformat()
        assert event.new_value["license_conditions"] == CONDITIONS
        assert event.new_value["closed_pause"]["id"] == "pause-1"

    def test_another_pause_is_left_untouched(self, repo, pauses, roles, audit_log):
        repo.get.return_value = a_procedure(MunicipalStatus.PRESENTED, 1)
        pauses.get_open_pause.return_value = a_pause(reason=PauseReason.INTERNAL_DECISION)

        result = GrantLicense(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
            a_context(), CODE, GRANT_DATA
        )

        assert result.error is None
        pauses.close.assert_not_called()
        pauses.set_paused.assert_not_called()
        assert "closed_pause" not in events(audit_log)[0].new_value

    @pytest.mark.parametrize("status", [MunicipalStatus.REQUIREMENT, MunicipalStatus.GRANTED])
    def test_invalid_transition_is_409_and_audited(self, repo, pauses, roles, audit_log, status):
        repo.get.return_value = a_procedure(status, 2)

        result = GrantLicense(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
            a_context(), CODE, GRANT_DATA
        )

        assert isinstance(result.error, InvalidTransition)
        repo.save.assert_not_called()
        assert rejected(audit_log)[0].new_value == {"error": "invalid_transition"}

    @pytest.mark.parametrize(
        "data",
        [
            None,
            {},
            {"conditions": []},
            {"conditions": "una condición"},
            {"conditions": ["ok", " "]},
        ],
    )
    def test_invalid_conditions_are_422_and_audited(self, repo, pauses, roles, audit_log, data):
        repo.get.return_value = a_procedure()

        result = GrantLicense(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
            a_context(), CODE, data
        )

        assert isinstance(result.error, InvalidField)
        repo.save.assert_not_called()
        assert rejected(audit_log)[0].new_value == {"error": "invalid_field"}

    def test_unknown_project_raises(self, repo, pauses, roles, audit_log):
        repo.get_project.return_value = None

        with pytest.raises(ProjectNotFound):
            GrantLicense(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
                a_context(), CODE, GRANT_DATA
            )

    def test_missing_procedure_is_404(self, repo, pauses, roles, audit_log):
        with pytest.raises(ProcedureNotFound):
            GrantLicense(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
                a_context(), CODE, GRANT_DATA
            )

    def test_without_edition_is_forbidden(self, repo, pauses, roles, audit_log):
        repo.get.return_value = a_procedure()
        roles.roles_of.return_value = frozenset()

        result = GrantLicense(repo, pauses, roles, audit_log, clock=lambda: NOW).execute(
            a_context(), CODE, GRANT_DATA
        )

        assert isinstance(result.error, Forbidden)
        repo.save.assert_not_called()


MADRID_AFTER_MIDNIGHT = datetime(2026, 3, 29, 23, 30, tzinfo=timezone.utc)
MADRID_TODAY = date(2026, 3, 30)


class TestStudioToday:
    """«Today» is the Madrid calendar day: 23:30 UTC on 29 March is already 30 March."""

    def test_presenting_uses_the_madrid_date(self, repo, pauses, roles, audit_log):
        result = PresentProcedure(
            repo, pauses, roles, audit_log, clock=lambda: MADRID_AFTER_MIDNIGHT
        ).execute(a_context(), CODE, {"expected_resumption": "2026-04-30"})

        assert result.error is None
        assert result.procedure.procedure.presented_on == MADRID_TODAY
        assert pauses.add.call_args.args[0].started_on == MADRID_TODAY

    def test_an_expected_answer_on_the_utc_date_is_already_in_the_past(
        self, repo, pauses, roles, audit_log
    ):
        result = PresentProcedure(
            repo, pauses, roles, audit_log, clock=lambda: MADRID_AFTER_MIDNIGHT
        ).execute(a_context(), CODE, {"expected_resumption": "2026-03-29"})

        assert isinstance(result.error, InvalidField)
        assert result.error.field == "expected_resumption"

    def test_registering_closes_the_wait_on_the_madrid_date(self, repo, pauses, roles, audit_log):
        repo.get.return_value = a_procedure(MunicipalStatus.PRESENTED, 1)
        pauses.get_open_pause.return_value = a_pause()

        result = RegisterRequirement(
            repo, pauses, roles, audit_log, clock=lambda: MADRID_AFTER_MIDNIGHT
        ).execute(a_context(), CODE, REQUIREMENT_DATA)

        assert result.error is None
        pauses.close.assert_called_once_with("pause-1", MADRID_TODAY, "demo-user")

    def test_correcting_uses_the_madrid_date(self, repo, pauses, roles, audit_log):
        requirement = a_requirement(done=True)
        repo.get.return_value = a_procedure(
            MunicipalStatus.REQUIREMENT, 2, requirements=[requirement]
        )

        result = CorrectRequirement(
            repo, pauses, roles, audit_log, clock=lambda: MADRID_AFTER_MIDNIGHT
        ).execute(a_context(), CODE, "requirement-1", {"expected_resumption": "2026-04-30"})

        assert result.error is None
        assert result.procedure.procedure.requirements[0].completed_on == MADRID_TODAY

    def test_granting_uses_the_madrid_date(self, repo, pauses, roles, audit_log):
        repo.get.return_value = a_procedure(MunicipalStatus.PRESENTED, 2)
        pauses.get_open_pause.return_value = a_pause()

        result = GrantLicense(
            repo, pauses, roles, audit_log, clock=lambda: MADRID_AFTER_MIDNIGHT
        ).execute(a_context(), CODE, GRANT_DATA)

        assert result.error is None
        assert result.procedure.procedure.granted_on == MADRID_TODAY
        pauses.close.assert_called_once_with("pause-1", MADRID_TODAY, "demo-user")

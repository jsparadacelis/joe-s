"""Weekly commitment and WIP limit use cases (RGB-40) with simulated ports.

Names fixed here (`backend.app.tasks.application.*`):
- `commit_task.CommitTask(repo, roles, audit_log, clock)`
  `.execute(context, code, task_id, week_start) -> CommitmentResult`
- `withdraw_commitment.WithdrawCommitment(repo, roles, audit_log, clock)`
  `.execute(context, code, task_id, week_start) -> CommitmentResult`
- `record_miss_cause.RecordMissCause(repo, roles, audit_log, clock)`
  `.execute(context, code, task_id, week_start, data) -> CommitmentResult`
- `edit_wip_limit.EditWipLimit(repo, roles, audit_log)`
  `.execute(context, code, data) -> WipLimitResult`
"""

from dataclasses import replace
from datetime import date, datetime, timezone
from unittest.mock import create_autospec

import pytest

from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.access.domain.project_roles import ProjectRole
from backend.app.audit.domain.ports import AuditLog
from backend.app.study.domain.context import Role
from backend.app.tasks.application.commit_task import CommitTask
from backend.app.tasks.application.edit_wip_limit import EditWipLimit
from backend.app.tasks.application.record_miss_cause import RecordMissCause
from backend.app.tasks.application.view import CommitmentView
from backend.app.tasks.application.withdraw_commitment import WithdrawCommitment
from backend.app.tasks.domain.errors import (
    CommitmentAlreadyFulfilled,
    CommitmentNotActive,
    CommitmentNotFound,
    Forbidden,
    InvalidField,
    MissCauseTooEarly,
    ProjectNotFound,
    TaskNotCommittable,
    TaskNotFound,
    TaskReadOnly,
    WithdrawalClosed,
)
from backend.app.tasks.domain.ports import TaskRepository
from backend.app.tasks.domain.task import TaskStatus
from backend.tests.tasks.application.support import (
    CAUSE,
    CODE,
    EDITOR,
    NOW,
    PROJECT,
    REASON,
    TODAY,
    WEEK,
    a_commitment,
    a_context,
    a_task,
    events,
    fixed_clock,
    rejected,
)

NEXT_WEEK = date(2026, 12, 21)
FRIDAY_NOW = datetime(2026, 12, 18, 10, 0, tzinfo=timezone.utc)
FRIDAY = date(2026, 12, 18)


@pytest.fixture
def repo():
    repository = create_autospec(TaskRepository, spec_set=True, instance=True)
    repository.get_project.return_value = PROJECT
    repository.get_task.return_value = a_task()
    repository.get_commitment.return_value = None
    repository.is_member.return_value = True
    repository.add_commitment.side_effect = lambda project_id, commitment: replace(
        commitment, id="commitment-1"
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


class TestCommitTask:
    def test_a_todo_task_can_be_committed_for_the_current_week(self, repo, roles, audit_log):
        result = CommitTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", "2026-12-14"
        )

        assert result.error is None
        assert isinstance(result.commitment, CommitmentView)
        saved = result.commitment.commitment
        assert (saved.id, saved.task_id, saved.week_start, saved.version) == (
            "commitment-1",
            "task-1",
            WEEK,
            1,
        )
        assert saved.committed_by == "demo-user"
        assert result.commitment.fulfilled is False
        repo.add_commitment.assert_called_once()
        (event,) = events(audit_log)
        assert (event.entity, event.entity_id, event.action, event.version) == (
            "task_commitment",
            "commitment-1",
            "commit",
            1,
        )
        assert event.new_value == {
            "task_id": "task-1",
            "week_start": "2026-12-14",
            "committed_by": "demo-user",
            "withdrawn_at": None,
            "miss_cause": None,
            "cause_recorded_by": None,
        }

    def test_the_next_week_can_be_committed_too(self, repo, roles, audit_log):
        result = CommitTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", "2026-12-21"
        )

        assert result.commitment.commitment.week_start == NEXT_WEEK

    @pytest.mark.parametrize("week_start", ["2026-12-07", "2026-12-28"])
    def test_other_weeks_are_rejected(self, repo, roles, audit_log, week_start):
        result = CommitTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", week_start
        )

        assert isinstance(result.error, InvalidField)
        assert result.error.field == "week_start"
        repo.add_commitment.assert_not_called()
        assert rejected(audit_log)

    @pytest.mark.parametrize("week_start", ["2026-12-15", "not-a-date", ""])
    def test_a_non_monday_or_malformed_week_is_rejected(self, repo, roles, audit_log, week_start):
        result = CommitTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", week_start
        )

        assert isinstance(result.error, InvalidField)
        assert result.error.field == "week_start"
        assert rejected(audit_log)

    @pytest.mark.parametrize("status", [TaskStatus.DONE, TaskStatus.DISCARDED])
    def test_only_todo_and_in_progress_tasks_can_be_committed(self, repo, roles, audit_log, status):
        repo.get_task.return_value = a_task(status, completed_on=TODAY)

        result = CommitTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", "2026-12-14"
        )

        assert isinstance(result.error, TaskNotCommittable)
        repo.add_commitment.assert_not_called()
        assert rejected(audit_log)

    def test_a_previous_phase_task_is_read_only(self, repo, roles, audit_log):
        repo.get_task.return_value = a_task(phase=3)

        result = CommitTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", "2026-12-14"
        )

        assert isinstance(result.error, TaskReadOnly)
        assert rejected(audit_log)

    def test_an_active_commitment_is_idempotent(self, repo, roles, audit_log):
        existing = a_commitment()
        repo.get_commitment.return_value = existing

        result = CommitTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", "2026-12-14"
        )

        assert result.error is None
        assert result.commitment.commitment is existing
        repo.add_commitment.assert_not_called()
        repo.save_commitment.assert_not_called()
        assert events(audit_log) == []

    def test_recommitting_a_withdrawn_commitment_reuses_the_row(self, repo, roles, audit_log):
        repo.get_commitment.return_value = a_commitment(
            withdrawn_at=datetime(2026, 12, 15, 9, 0, tzinfo=timezone.utc), version=2
        )

        result = CommitTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", "2026-12-14"
        )

        saved = result.commitment.commitment
        assert (saved.id, saved.version, saved.withdrawn_at) == ("commitment-1", 3, None)
        repo.add_commitment.assert_not_called()
        repo.save_commitment.assert_called_once()
        (event,) = events(audit_log)
        assert (event.action, event.version) == ("recommit", 3)
        assert event.old_value["withdrawn_at"] == "2026-12-15T09:00:00+00:00"

    def test_a_non_editor_is_rejected_and_audited(self, repo, roles, audit_log):
        roles.roles_of.return_value = frozenset()

        result = CommitTask(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", "2026-12-14"
        )

        assert isinstance(result.error, Forbidden)
        assert rejected(audit_log)[0].action == "commit"

    def test_an_unknown_task_is_raised(self, repo, roles, audit_log):
        repo.get_task.return_value = None

        with pytest.raises(TaskNotFound):
            CommitTask(repo, roles, audit_log, fixed_clock()).execute(
                a_context(), CODE, "missing", "2026-12-14"
            )


class TestWithdrawCommitment:
    def test_a_commitment_can_be_withdrawn_before_friday(self, repo, roles, audit_log):
        existing = a_commitment()
        repo.get_commitment.return_value = existing

        result = WithdrawCommitment(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", "2026-12-14"
        )

        assert result.error is None
        saved = result.commitment.commitment
        assert (saved.id, saved.withdrawn_at, saved.version) == ("commitment-1", NOW, 2)
        assert saved.active is False
        repo.save_commitment.assert_called_once()
        (event,) = events(audit_log)
        assert (event.action, event.version) == ("withdraw", 2)

    def test_from_friday_withdrawal_is_closed(self, repo, roles, audit_log):
        repo.get_commitment.return_value = a_commitment()

        result = WithdrawCommitment(repo, roles, audit_log, fixed_clock(FRIDAY_NOW)).execute(
            a_context(), CODE, "task-1", "2026-12-14"
        )

        assert isinstance(result.error, WithdrawalClosed)
        repo.save_commitment.assert_not_called()
        assert rejected(audit_log)[0].action == "withdraw"

    def test_a_missing_commitment_is_404(self, repo, roles, audit_log):
        repo.get_commitment.return_value = None

        with pytest.raises(CommitmentNotFound):
            WithdrawCommitment(repo, roles, audit_log, fixed_clock()).execute(
                a_context(), CODE, "task-1", "2026-12-14"
            )

    def test_an_already_withdrawn_commitment_is_not_active(self, repo, roles, audit_log):
        repo.get_commitment.return_value = a_commitment(withdrawn_at=NOW)

        result = WithdrawCommitment(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", "2026-12-14"
        )

        assert isinstance(result.error, CommitmentNotActive)
        assert rejected(audit_log)

    def test_a_previous_phase_task_commitment_can_still_be_withdrawn(self, repo, roles, audit_log):
        repo.get_task.return_value = a_task(phase=3)
        repo.list_commitments.return_value = [a_commitment()]
        repo.get_commitment.return_value = a_commitment()

        result = WithdrawCommitment(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", "2026-12-14"
        )

        assert result.error is None
        assert result.commitment.commitment.active is False
        repo.save_commitment.assert_called_once()
        assert events(audit_log)[0].action == "withdraw"

    def test_a_non_monday_is_422_and_not_a_crash(self, repo, roles, audit_log):
        result = WithdrawCommitment(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", "2026-12-16"
        )

        assert isinstance(result.error, InvalidField)
        assert result.error.field == "week_start"
        assert rejected(audit_log)

    def test_a_non_editor_is_rejected(self, repo, roles, audit_log):
        repo.get_commitment.return_value = a_commitment()
        roles.roles_of.return_value = frozenset()

        result = WithdrawCommitment(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", "2026-12-14"
        )

        assert isinstance(result.error, Forbidden)


class TestRecordMissCause:
    def test_from_friday_a_miss_cause_is_recorded(self, repo, roles, audit_log):
        existing = a_commitment()
        repo.get_commitment.return_value = existing

        result = RecordMissCause(repo, roles, audit_log, fixed_clock(FRIDAY_NOW)).execute(
            a_context(), CODE, "task-1", "2026-12-14", {"cause": f"  {CAUSE}  "}
        )

        assert result.error is None
        saved = result.commitment.commitment
        assert (saved.miss_cause, saved.cause_recorded_by, saved.version) == (
            CAUSE,
            "demo-user",
            2,
        )
        repo.save_commitment.assert_called_once()
        (event,) = events(audit_log)
        assert (event.entity, event.action, event.version) == (
            "task_commitment",
            "miss_cause",
            2,
        )

    def test_before_friday_the_cause_is_too_early(self, repo, roles, audit_log):
        repo.get_commitment.return_value = a_commitment()

        result = RecordMissCause(repo, roles, audit_log, fixed_clock()).execute(
            a_context(), CODE, "task-1", "2026-12-14", {"cause": CAUSE}
        )

        assert isinstance(result.error, MissCauseTooEarly)
        repo.save_commitment.assert_not_called()
        assert rejected(audit_log)[0].action == "miss_cause"

    def test_later_weeks_and_previous_phase_or_discarded_tasks_are_allowed(
        self, repo, roles, audit_log
    ):
        week = date(2026, 12, 7)
        later = datetime(2026, 12, 22, 10, 0, tzinfo=timezone.utc)
        repo.get_task.return_value = a_task(
            TaskStatus.DISCARDED, phase=3, completed_on=None, discard_reason=REASON
        )
        repo.get_commitment.return_value = a_commitment(week_start=week)

        result = RecordMissCause(repo, roles, audit_log, fixed_clock(later)).execute(
            a_context(), CODE, "task-1", "2026-12-07", {"cause": CAUSE}
        )

        assert result.error is None
        assert result.commitment.commitment.miss_cause == CAUSE

    def test_an_inactive_commitment_does_not_accept_a_cause(self, repo, roles, audit_log):
        repo.get_commitment.return_value = a_commitment(withdrawn_at=NOW)

        result = RecordMissCause(repo, roles, audit_log, fixed_clock(FRIDAY_NOW)).execute(
            a_context(), CODE, "task-1", "2026-12-14", {"cause": CAUSE}
        )

        assert isinstance(result.error, CommitmentNotActive)
        assert rejected(audit_log)

    def test_a_fulfilled_commitment_does_not_accept_a_cause(self, repo, roles, audit_log):
        repo.get_task.return_value = a_task(TaskStatus.DONE, completed_on=TODAY)
        repo.get_commitment.return_value = a_commitment()

        result = RecordMissCause(repo, roles, audit_log, fixed_clock(FRIDAY_NOW)).execute(
            a_context(), CODE, "task-1", "2026-12-14", {"cause": CAUSE}
        )

        assert isinstance(result.error, CommitmentAlreadyFulfilled)
        assert rejected(audit_log)

    @pytest.mark.parametrize("data", [None, {}, {"cause": "  "}, {"cause": "x" * 1001}])
    def test_an_invalid_cause_is_422_and_audited(self, repo, roles, audit_log, data):
        repo.get_commitment.return_value = a_commitment()

        result = RecordMissCause(repo, roles, audit_log, fixed_clock(FRIDAY_NOW)).execute(
            a_context(), CODE, "task-1", "2026-12-14", data
        )

        assert isinstance(result.error, InvalidField)
        assert result.error.field == "cause"
        assert rejected(audit_log)

    def test_a_missing_commitment_is_404(self, repo, roles, audit_log):
        repo.get_commitment.return_value = None

        with pytest.raises(CommitmentNotFound):
            RecordMissCause(repo, roles, audit_log, fixed_clock(FRIDAY_NOW)).execute(
                a_context(), CODE, "task-1", "2026-12-14", {"cause": CAUSE}
            )

    def test_a_non_editor_is_rejected(self, repo, roles, audit_log):
        repo.get_commitment.return_value = a_commitment()
        roles.roles_of.return_value = frozenset()

        result = RecordMissCause(repo, roles, audit_log, fixed_clock(FRIDAY_NOW)).execute(
            a_context(), CODE, "task-1", "2026-12-14", {"cause": CAUSE}
        )

        assert isinstance(result.error, Forbidden)


class TestEditWipLimit:
    @pytest.mark.parametrize("limit", [1, 4, 20])
    def test_a_manager_sets_the_wip_limit(self, repo, roles, audit_log, limit):
        result = EditWipLimit(repo, roles, audit_log).execute(a_context(), CODE, {"limit": limit})

        assert result.error is None
        assert result.wip_limit == limit
        repo.set_wip_limit.assert_called_once_with("project-1", limit)
        (event,) = events(audit_log)
        assert (event.entity, event.entity_id, event.action) == (
            "project",
            "project-1",
            "edit_wip_limit",
        )
        assert event.old_value == {"wip_limit": 2}
        assert event.new_value == {"wip_limit": limit}

    @pytest.mark.parametrize("limit", [0, 21, -1, "4", 4.5, True, None])
    def test_the_limit_must_be_an_integer_between_1_and_20(self, repo, roles, audit_log, limit):
        result = EditWipLimit(repo, roles, audit_log).execute(a_context(), CODE, {"limit": limit})

        assert isinstance(result.error, InvalidField)
        assert result.error.field == "limit"
        repo.set_wip_limit.assert_not_called()
        assert rejected(audit_log)[0].action == "edit_wip_limit"

    def test_a_non_manager_is_rejected_and_audited(self, repo, roles, audit_log):
        roles.roles_of.return_value = frozenset({ProjectRole.ARCHITECT})
        context = a_context(role=Role.ARCHITECT)

        result = EditWipLimit(repo, roles, audit_log).execute(context, CODE, {"limit": 3})

        assert isinstance(result.error, Forbidden)
        repo.set_wip_limit.assert_not_called()
        assert rejected(audit_log)

    def test_a_director_of_another_project_is_rejected(self, repo, roles, audit_log):
        roles.roles_of.return_value = frozenset()
        context = a_context(role=Role.PROJECT_DIRECTOR)

        result = EditWipLimit(repo, roles, audit_log).execute(context, CODE, {"limit": 3})

        assert isinstance(result.error, Forbidden)

    def test_the_project_director_of_the_project_may_set_it(self, repo, roles, audit_log):
        roles.roles_of.return_value = frozenset({ProjectRole.PROJECT_DIRECTOR})

        result = EditWipLimit(repo, roles, audit_log).execute(
            a_context(role=Role.ARCHITECT), CODE, {"limit": 5}
        )

        assert result.error is None
        assert result.wip_limit == 5

    def test_an_unknown_project_is_raised(self, repo, roles, audit_log):
        repo.get_project.return_value = None

        with pytest.raises(ProjectNotFound):
            EditWipLimit(repo, roles, audit_log).execute(a_context(), CODE, {"limit": 3})

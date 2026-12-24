"""How tasks, commitments and the board are shown: data plus server-computed permissions."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

from backend.app.tasks.domain.commitment import (
    Commitment,
    can_record_cause,
    can_withdraw,
)
from backend.app.tasks.domain.errors import TaskError
from backend.app.tasks.domain.task import (
    Task,
    TaskPermissions,
    TaskStatus,
    permissions_for,
)


@dataclass(frozen=True)
class TaskView:
    task: Task
    permissions: TaskPermissions
    commitments: tuple[CommitmentView, ...] = field(default_factory=tuple)


@dataclass(frozen=True)
class TaskResult:
    task: TaskView | None
    error: TaskError | None


@dataclass(frozen=True)
class CommitmentView:
    commitment: Commitment
    fulfilled: bool
    can_withdraw: bool
    can_record_cause: bool
    task_id: str
    task_title: str
    task_phase: int
    task_status: TaskStatus


@dataclass(frozen=True)
class CommitmentResult:
    commitment: CommitmentView | None
    error: TaskError | None


@dataclass(frozen=True)
class BoardPermissions:
    can_edit: bool
    can_edit_wip_limit: bool


@dataclass(frozen=True)
class BoardView:
    phase: int
    current_phase: int
    week_start: date
    wip_limit: int
    over_limit: bool
    todo: list[TaskView]
    in_progress: list[TaskView]
    done_this_week: list[TaskView]
    commitment_total: int
    commitment_fulfilled: int
    pending_causes: list[CommitmentView]
    permissions: BoardPermissions


@dataclass(frozen=True)
class WipLimitResult:
    wip_limit: int | None
    error: TaskError | None


def task_view(
    task: Task,
    *,
    can_edit_project: bool,
    current_phase: int,
    today: date,
    commitments: tuple[CommitmentView, ...] = (),
) -> TaskView:
    committed_weeks = {item.commitment.week_start for item in commitments if item.commitment.active}
    return TaskView(
        task,
        permissions_for(
            task,
            can_edit_project=can_edit_project,
            current_phase=current_phase,
            today=today,
            committed_weeks=committed_weeks,
        ),
        commitments=commitments,
    )


def commitment_view(
    commitment: Commitment,
    task: Task,
    *,
    can_edit_project: bool,
    today: date,
) -> CommitmentView:
    fulfilled = commitment.fulfilled_by(task)
    return CommitmentView(
        commitment=commitment,
        fulfilled=fulfilled,
        can_withdraw=(
            can_edit_project and commitment.active and can_withdraw(commitment.week_start, today)
        ),
        can_record_cause=(
            can_edit_project
            and commitment.active
            and can_record_cause(commitment.week_start, today)
            and not fulfilled
        ),
        task_id=task.id,
        task_title=task.title,
        task_phase=task.phase,
        task_status=task.status,
    )

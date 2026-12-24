"""How tasks, commitments and the board are shown: data plus server-computed permissions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from backend.app.tasks.domain.commitment import Commitment
from backend.app.tasks.domain.errors import TaskError
from backend.app.tasks.domain.task import Task, TaskPermissions, permissions_for


@dataclass(frozen=True)
class TaskView:
    task: Task
    permissions: TaskPermissions


@dataclass(frozen=True)
class TaskResult:
    task: TaskView | None
    error: TaskError | None


@dataclass(frozen=True)
class CommitmentView:
    commitment: Commitment
    fulfilled: bool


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
) -> TaskView:
    return TaskView(
        task,
        permissions_for(
            task,
            can_edit_project=can_edit_project,
            current_phase=current_phase,
            today=today,
        ),
    )


def commitment_view(commitment: Commitment, task: Task) -> CommitmentView:
    return CommitmentView(commitment, commitment.fulfilled_by(task))

"""Task board routes (RGB-40): tasks by phase, weekly commitments and the project WIP limit.

Reading is open to any member of the study; every write is checked by the central policy inside
the use cases. No AI path exists here.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from backend.app.api.dependencies import (
    CommitTaskUnitOfWork,
    CreateTaskUnitOfWork,
    EditTaskUnitOfWork,
    EditWipLimitUnitOfWork,
    ListTasksUnitOfWork,
    RecordMissCauseUnitOfWork,
    TransitionTaskUnitOfWork,
    WithdrawCommitmentUnitOfWork,
    commit_task_unit_of_work,
    create_task_unit_of_work,
    edit_task_unit_of_work,
    edit_wip_limit_unit_of_work,
    list_tasks_unit_of_work,
    record_miss_cause_unit_of_work,
    request_context,
    transition_task_unit_of_work,
    withdraw_commitment_unit_of_work,
)
from backend.app.study.domain.context import RequestContext
from backend.app.tasks.application.view import BoardView, CommitmentView, TaskView
from backend.app.tasks.domain.errors import (
    CommitmentAlreadyFulfilled,
    CommitmentNotActive,
    CommitmentNotFound,
    Forbidden,
    InvalidTransition,
    MissCauseTooEarly,
    ProjectNotFound,
    TaskError,
    TaskLocked,
    TaskNotCommittable,
    TaskNotFound,
    TaskReadOnly,
    WithdrawalClosed,
)

router = APIRouter(prefix="/api/projects/{code}", tags=["tasks"])

Context = Annotated[RequestContext, Depends(request_context)]
ReadUnit = Annotated[ListTasksUnitOfWork, Depends(list_tasks_unit_of_work)]
CreateUnit = Annotated[CreateTaskUnitOfWork, Depends(create_task_unit_of_work)]
EditUnit = Annotated[EditTaskUnitOfWork, Depends(edit_task_unit_of_work)]
TransitionUnit = Annotated[TransitionTaskUnitOfWork, Depends(transition_task_unit_of_work)]
CommitUnit = Annotated[CommitTaskUnitOfWork, Depends(commit_task_unit_of_work)]
WithdrawUnit = Annotated[WithdrawCommitmentUnitOfWork, Depends(withdraw_commitment_unit_of_work)]
MissCauseUnit = Annotated[RecordMissCauseUnitOfWork, Depends(record_miss_cause_unit_of_work)]
WipLimitUnit = Annotated[EditWipLimitUnitOfWork, Depends(edit_wip_limit_unit_of_work)]

NOT_FOUND = (ProjectNotFound, TaskNotFound, CommitmentNotFound)

_STATUS = {
    Forbidden: 403,
    InvalidTransition: 409,
    TaskLocked: 409,
    TaskReadOnly: 409,
    TaskNotCommittable: 409,
    WithdrawalClosed: 409,
    CommitmentNotActive: 409,
    MissCauseTooEarly: 409,
    CommitmentAlreadyFulfilled: 409,
}


def _task_json(view: TaskView) -> dict[str, Any]:
    task = view.task
    return {
        "id": task.id,
        "project_id": task.project_id,
        "phase": task.phase,
        "title": task.title,
        "assignee_id": task.assignee_id,
        "status": task.status.value,
        "discard_reason": task.discard_reason,
        "completed_on": None if task.completed_on is None else task.completed_on.isoformat(),
        "created_by": task.created_by,
        "version": task.version,
        "permissions": {
            "can_edit": view.permissions.can_edit,
            "actions": list(view.permissions.actions),
            "can_commit_weeks": [week.isoformat() for week in view.permissions.can_commit_weeks],
        },
        "commitments": [_task_commitment_json(item) for item in view.commitments],
    }


def _task_commitment_json(view: CommitmentView) -> dict[str, Any]:
    return {
        "week_start": view.commitment.week_start.isoformat(),
        "fulfilled": view.fulfilled,
        "miss_cause": view.commitment.miss_cause,
        "permissions": {
            "can_withdraw": view.can_withdraw,
            "can_record_cause": view.can_record_cause,
        },
    }


def _commitment_json(view: CommitmentView) -> dict[str, Any]:
    commitment = view.commitment
    return {
        "id": commitment.id,
        "project_id": commitment.project_id,
        "task_id": commitment.task_id,
        "week_start": commitment.week_start.isoformat(),
        "committed_by": commitment.committed_by,
        "committed_at": commitment.committed_at.isoformat(),
        "withdrawn_at": (
            None if commitment.withdrawn_at is None else commitment.withdrawn_at.isoformat()
        ),
        "miss_cause": commitment.miss_cause,
        "cause_recorded_by": commitment.cause_recorded_by,
        "cause_recorded_at": (
            None
            if commitment.cause_recorded_at is None
            else commitment.cause_recorded_at.isoformat()
        ),
        "version": commitment.version,
        "active": commitment.active,
        "fulfilled": view.fulfilled,
        "task_title": view.task_title,
        "task_phase": view.task_phase,
        "task_status": view.task_status.value,
        "can_record_cause": view.can_record_cause,
    }


def _board_json(board: BoardView) -> dict[str, Any]:
    return {
        "phase": board.phase,
        "current_phase": board.current_phase,
        "week_start": board.week_start.isoformat(),
        "wip_limit": board.wip_limit,
        "over_limit": board.over_limit,
        "columns": {
            "todo": [_task_json(view) for view in board.todo],
            "in_progress": [_task_json(view) for view in board.in_progress],
            "done_this_week": [_task_json(view) for view in board.done_this_week],
        },
        "commitment": {
            "total": board.commitment_total,
            "fulfilled": board.commitment_fulfilled,
        },
        "pending_causes": [_commitment_json(view) for view in board.pending_causes],
        "permissions": {
            "can_edit": board.permissions.can_edit,
            "can_edit_wip_limit": board.permissions.can_edit_wip_limit,
        },
    }


def _not_found(error: TaskError) -> HTTPException:
    return HTTPException(404, detail={"code": error.code, "message": error.message})


def _rejection(error: TaskError) -> HTTPException:
    detail: dict[str, Any] = {
        "code": error.code,
        "message": error.message,
        **error.details(),
    }
    return HTTPException(_STATUS.get(type(error), 422), detail=detail)


def _answer_task(result: Any) -> dict[str, Any]:
    if result.error is not None:
        raise _rejection(result.error)
    return _task_json(result.task)


def _answer_commitment(result: Any) -> dict[str, Any]:
    if result.error is not None:
        raise _rejection(result.error)
    return _commitment_json(result.commitment)


def _phase(raw: str | None) -> Any:
    if raw is None:
        return None
    try:
        return int(raw)
    except ValueError:
        return raw


@router.get("/tasks")
def list_tasks(
    code: str, context: Context, open_unit: ReadUnit, phase: str | None = None
) -> dict[str, Any]:
    try:
        with open_unit(context) as reader:
            board = reader.read(context, code, _phase(phase))
    except NOT_FOUND as error:
        raise _not_found(error) from error
    except TaskError as error:
        raise _rejection(error) from error
    return _board_json(board)


@router.post("/tasks", status_code=201)
def create_task(code: str, body: dict, context: Context, open_unit: CreateUnit) -> dict:
    try:
        with open_unit(context) as writer:
            result = writer.execute(context, code, body)
    except NOT_FOUND as error:
        raise _not_found(error) from error
    return _answer_task(result)


@router.patch("/tasks/{task_id}")
def edit_task(code: str, task_id: str, body: dict, context: Context, open_unit: EditUnit) -> dict:
    try:
        with open_unit(context) as writer:
            result = writer.execute(context, code, task_id, body)
    except NOT_FOUND as error:
        raise _not_found(error) from error
    return _answer_task(result)


@router.post("/tasks/{task_id}/transitions")
def transition_task(
    code: str, task_id: str, body: dict, context: Context, open_unit: TransitionUnit
) -> dict:
    try:
        with open_unit(context) as writer:
            result = writer.execute(context, code, task_id, body.get("action"), body.get("reason"))
    except NOT_FOUND as error:
        raise _not_found(error) from error
    return _answer_task(result)


@router.put("/tasks/{task_id}/commitments/{week_start}")
def commit_task(
    code: str, task_id: str, week_start: str, context: Context, open_unit: CommitUnit
) -> dict:
    try:
        with open_unit(context) as writer:
            result = writer.execute(context, code, task_id, week_start)
    except NOT_FOUND as error:
        raise _not_found(error) from error
    return _answer_commitment(result)


@router.delete("/tasks/{task_id}/commitments/{week_start}")
def withdraw_commitment(
    code: str, task_id: str, week_start: str, context: Context, open_unit: WithdrawUnit
) -> dict:
    try:
        with open_unit(context) as writer:
            result = writer.execute(context, code, task_id, week_start)
    except NOT_FOUND as error:
        raise _not_found(error) from error
    return _answer_commitment(result)


@router.put("/tasks/{task_id}/commitments/{week_start}/miss-cause")
def record_miss_cause(
    code: str,
    task_id: str,
    week_start: str,
    body: dict,
    context: Context,
    open_unit: MissCauseUnit,
) -> dict:
    try:
        with open_unit(context) as writer:
            result = writer.execute(context, code, task_id, week_start, body)
    except NOT_FOUND as error:
        raise _not_found(error) from error
    return _answer_commitment(result)


@router.put("/wip-limit")
def edit_wip_limit(
    code: str, body: dict, context: Context, open_unit: WipLimitUnit
) -> dict[str, Any]:
    try:
        with open_unit(context) as writer:
            result = writer.execute(context, code, body)
    except NOT_FOUND as error:
        raise _not_found(error) from error
    if result.error is not None:
        raise _rejection(result.error)
    return {"wip_limit": result.wip_limit}

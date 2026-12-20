"""Municipal procedure routes (RGB-37): presentation, requirements, corrections and license.

An internal record of the phase 4 milestones, not a project state. Reading is open to any member
of the study; every write needs an edition of the project (decided by the central policy, in the
use cases). Rejections are audited inside the transaction before answering. No AI path exists.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from backend.app.api.dependencies import (
    CorrectRequirementUnitOfWork,
    GrantLicenseUnitOfWork,
    MunicipalProcedureUnitOfWork,
    PresentProcedureUnitOfWork,
    RegisterRequirementUnitOfWork,
    ToggleRequirementTaskUnitOfWork,
    correct_requirement_unit_of_work,
    grant_license_unit_of_work,
    municipal_procedure_unit_of_work,
    present_procedure_unit_of_work,
    register_requirement_unit_of_work,
    request_context,
    toggle_requirement_task_unit_of_work,
)
from backend.app.municipal.application.view import MunicipalResult, MunicipalView
from backend.app.municipal.domain.errors import (
    AlreadyPresented,
    Forbidden,
    InvalidTransition,
    IssuedDeliverableMissing,
    MunicipalError,
    NotInPhaseFour,
    PendingTasks,
    ProcedureNotFound,
    ProjectNotFound,
    ProjectPaused,
    RequirementNotFound,
    TaskNotFound,
)
from backend.app.municipal.domain.procedure import Requirement
from backend.app.study.domain.context import RequestContext

router = APIRouter(prefix="/api/projects/{code}/municipal", tags=["municipal"])

Context = Annotated[RequestContext, Depends(request_context)]
ReadUnit = Annotated[MunicipalProcedureUnitOfWork, Depends(municipal_procedure_unit_of_work)]
PresentUnit = Annotated[PresentProcedureUnitOfWork, Depends(present_procedure_unit_of_work)]
RequireUnit = Annotated[RegisterRequirementUnitOfWork, Depends(register_requirement_unit_of_work)]
TaskUnit = Annotated[ToggleRequirementTaskUnitOfWork, Depends(toggle_requirement_task_unit_of_work)]
CorrectUnit = Annotated[CorrectRequirementUnitOfWork, Depends(correct_requirement_unit_of_work)]
LicenseUnit = Annotated[GrantLicenseUnitOfWork, Depends(grant_license_unit_of_work)]

_NOT_FOUND = (ProjectNotFound, ProcedureNotFound, RequirementNotFound, TaskNotFound)
_STATUS = {
    Forbidden: 403,
    AlreadyPresented: 409,
    NotInPhaseFour: 409,
    ProjectPaused: 409,
    InvalidTransition: 409,
    PendingTasks: 409,
    IssuedDeliverableMissing: 409,
}


def _iso(value: Any) -> str | None:
    return None if value is None else value.isoformat()


def _requirement_json(requirement: Requirement) -> dict[str, Any]:
    return {
        "id": requirement.id,
        "description": requirement.description,
        "received_on": _iso(requirement.received_on),
        "due_on": _iso(requirement.due_on),
        "status": requirement.status.value,
        "completed_on": _iso(requirement.completed_on),
        "issued_deliverable_id": requirement.issued_deliverable_id,
        "issued_version": requirement.issued_version,
        "correction_deliverable_id": requirement.correction_deliverable_id,
        "correction_version": requirement.correction_version,
        "tasks": [
            {"id": task.id, "description": task.description, "done": task.done}
            for task in requirement.tasks
        ],
    }


def _procedure_json(view: MunicipalView) -> dict[str, Any]:
    procedure = view.procedure
    return {
        "id": procedure.id,
        "status": procedure.status.value,
        "presented_on": _iso(procedure.presented_on),
        "granted_on": _iso(procedure.granted_on),
        "license_conditions": list(procedure.license_conditions),
        "version": procedure.version,
        "requirements": [_requirement_json(r) for r in procedure.requirements],
        "expected_answer": _iso(view.expected_answer),
        "permissions": {
            "can_edit_project": view.permissions.can_edit_project,
            "actions": list(view.permissions.actions),
        },
    }


def _not_found(error: MunicipalError) -> HTTPException:
    return HTTPException(404, detail={"code": error.code, "message": error.message})


def _answer(result: MunicipalResult) -> dict[str, Any]:
    # The transaction has already committed: the rejection is audited before responding.
    if result.error is not None:
        error = result.error
        detail: dict[str, Any] = {"code": error.code, "message": error.message, **error.details()}
        raise HTTPException(_STATUS.get(type(error), 422), detail=detail)
    return _procedure_json(result.procedure)


@router.get("")
def get_procedure(code: str, context: Context, open_unit: ReadUnit) -> dict:
    try:
        with open_unit(context) as reader:
            view = reader.read(context, code)
            can_present = view is None and reader.can_present(context, code)
    except ProjectNotFound as error:
        raise _not_found(error) from error
    return {
        "procedure": None if view is None else _procedure_json(view),
        "can_present": can_present,
    }


@router.post("", status_code=201)
def present_procedure(code: str, body: dict, context: Context, open_unit: PresentUnit) -> dict:
    try:
        with open_unit(context) as writer:
            result = writer.execute(context, code, body)
    except _NOT_FOUND as error:
        raise _not_found(error) from error
    return _answer(result)


@router.post("/requirements", status_code=201)
def register_requirement(code: str, body: dict, context: Context, open_unit: RequireUnit) -> dict:
    try:
        with open_unit(context) as writer:
            result = writer.execute(context, code, body)
    except _NOT_FOUND as error:
        raise _not_found(error) from error
    return _answer(result)


@router.patch("/requirements/{requirement_id}/tasks/{task_id}")
def toggle_task(
    code: str, requirement_id: str, task_id: str, body: dict, context: Context, open_unit: TaskUnit
) -> dict:
    try:
        with open_unit(context) as writer:
            result = writer.execute(context, code, requirement_id, task_id, body)
    except _NOT_FOUND as error:
        raise _not_found(error) from error
    return _answer(result)


@router.post("/requirements/{requirement_id}/correct")
def correct_requirement(
    code: str, requirement_id: str, body: dict, context: Context, open_unit: CorrectUnit
) -> dict:
    try:
        with open_unit(context) as writer:
            result = writer.execute(context, code, requirement_id, body)
    except _NOT_FOUND as error:
        raise _not_found(error) from error
    return _answer(result)


@router.post("/license")
def grant_license(code: str, body: dict, context: Context, open_unit: LicenseUnit) -> dict:
    try:
        with open_unit(context) as writer:
            result = writer.execute(context, code, body)
    except _NOT_FOUND as error:
        raise _not_found(error) from error
    return _answer(result)

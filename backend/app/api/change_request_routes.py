"""Change request routes (RGB-38): the change log of a project and its lifecycle.

Reading is open to any member of the study; creating, editing, analyzing and implementing need
an edition of the project; recording the promoter's approval or rejection needs the project's
director (all decided by the central policy, in the use cases).
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from backend.app.api.dependencies import (
    CreateChangeRequestUnitOfWork,
    EditChangeRequestUnitOfWork,
    ListChangeRequestsUnitOfWork,
    TransitionChangeRequestUnitOfWork,
    create_change_request_unit_of_work,
    edit_change_request_unit_of_work,
    list_change_requests_unit_of_work,
    request_context,
    transition_change_request_unit_of_work,
)
from backend.app.changes.application.view import ChangeRequestView
from backend.app.changes.domain.errors import (
    ChangeRequestLocked,
    ChangeRequestNotFound,
    Forbidden,
    InvalidTransition,
    ProjectNotFound,
)
from backend.app.study.domain.context import RequestContext

router = APIRouter(prefix="/api/projects/{code}/change-requests", tags=["change-requests"])

Context = Annotated[RequestContext, Depends(request_context)]
ReadUnit = Annotated[ListChangeRequestsUnitOfWork, Depends(list_change_requests_unit_of_work)]
CreateUnit = Annotated[CreateChangeRequestUnitOfWork, Depends(create_change_request_unit_of_work)]
EditUnit = Annotated[EditChangeRequestUnitOfWork, Depends(edit_change_request_unit_of_work)]
TransitionUnit = Annotated[
    TransitionChangeRequestUnitOfWork, Depends(transition_change_request_unit_of_work)
]

_STATUS = {
    Forbidden: 403,
    InvalidTransition: 409,
    ChangeRequestLocked: 409,
}


def _change_json(view: ChangeRequestView) -> dict[str, Any]:
    change = view.change_request
    return {
        "id": change.id,
        **change.form(),
        "status": change.status.value,
        "version": change.version,
        "decision_date": None if change.decision_date is None else change.decision_date.isoformat(),
        "decision_medium": None if change.decision_medium is None else change.decision_medium.value,
        "decided_by": change.decided_by,
        "permissions": {
            "can_edit": view.permissions.can_edit,
            "actions": list(view.permissions.actions),
        },
    }


def _not_found(error: ProjectNotFound | ChangeRequestNotFound) -> HTTPException:
    return HTTPException(404, detail={"code": error.code, "message": error.message})


def _rejection(error: Any) -> HTTPException:
    detail: dict[str, Any] = {"code": error.code, "message": error.message}
    if hasattr(error, "details"):
        detail.update(error.details())
    return HTTPException(_STATUS.get(type(error), 422), detail=detail)


@router.get("")
def list_change_requests(code: str, context: Context, open_unit: ReadUnit) -> list[dict]:
    try:
        with open_unit(context) as reader:
            views = reader.read(context, code)
    except ProjectNotFound as error:
        raise _not_found(error) from error
    return [_change_json(view) for view in views]


@router.post("", status_code=201)
def create_change_request(code: str, body: dict, context: Context, open_unit: CreateUnit) -> dict:
    try:
        with open_unit(context) as writer:
            result = writer.execute(context, code, body)
    except ProjectNotFound as error:
        raise _not_found(error) from error
    # The transaction has already committed: the rejection is audited before responding.
    if result.error is not None:
        raise _rejection(result.error)
    return _change_json(result.change_request)


@router.patch("/{change_request_id}")
def edit_change_request(
    code: str, change_request_id: str, body: dict, context: Context, open_unit: EditUnit
) -> dict:
    try:
        with open_unit(context) as writer:
            result = writer.execute(context, code, change_request_id, body)
    except (ProjectNotFound, ChangeRequestNotFound) as error:
        raise _not_found(error) from error
    if result.error is not None:
        raise _rejection(result.error)
    return _change_json(result.change_request)


@router.post("/{change_request_id}/transitions")
def transition_change_request(
    code: str, change_request_id: str, body: dict, context: Context, open_unit: TransitionUnit
) -> dict:
    try:
        with open_unit(context) as writer:
            result = writer.execute(
                context,
                code,
                change_request_id,
                body.get("action"),
                decision_date=body.get("decision_date"),
                decision_medium=body.get("decision_medium"),
            )
    except (ProjectNotFound, ChangeRequestNotFound) as error:
        raise _not_found(error) from error
    if result.error is not None:
        raise _rejection(result.error)
    return _change_json(result.change_request)

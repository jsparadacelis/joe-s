"""Deliverable routes (RGB-36): the project's documents and their documentary lifecycle.

Reading is open to any member of the study; creating and editing need an edition of the
project; approving needs the project's technical lead and issuing its licensed signatory (all
decided by the central policy, in the use cases). No AI path exists here.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from backend.app.api.dependencies import (
    CreateDeliverableUnitOfWork,
    EditDeliverableUnitOfWork,
    ListDeliverablesUnitOfWork,
    TransitionDeliverableUnitOfWork,
    create_deliverable_unit_of_work,
    edit_deliverable_unit_of_work,
    list_deliverables_unit_of_work,
    request_context,
    transition_deliverable_unit_of_work,
)
from backend.app.deliverables.application.view import DeliverableView
from backend.app.deliverables.domain.errors import (
    DeliverableLocked,
    DeliverableNotFound,
    Forbidden,
    InvalidTransition,
    ProjectNotFound,
)
from backend.app.study.domain.context import RequestContext

router = APIRouter(prefix="/api/projects/{code}/deliverables", tags=["deliverables"])

Context = Annotated[RequestContext, Depends(request_context)]
ReadUnit = Annotated[ListDeliverablesUnitOfWork, Depends(list_deliverables_unit_of_work)]
CreateUnit = Annotated[CreateDeliverableUnitOfWork, Depends(create_deliverable_unit_of_work)]
EditUnit = Annotated[EditDeliverableUnitOfWork, Depends(edit_deliverable_unit_of_work)]
TransitionUnit = Annotated[
    TransitionDeliverableUnitOfWork, Depends(transition_deliverable_unit_of_work)
]

_STATUS = {
    Forbidden: 403,
    InvalidTransition: 409,
    DeliverableLocked: 409,
}


def _deliverable_json(view: DeliverableView) -> dict[str, Any]:
    deliverable = view.deliverable
    return {
        "id": deliverable.id,
        "name": deliverable.name,
        "phase": deliverable.phase,
        "status": deliverable.status.value,
        "version": deliverable.version,
        "author": deliverable.author,
        "reviewer": deliverable.reviewer,
        "approver": deliverable.approver,
        "signatory": deliverable.signatory,
        "issued_at": None if deliverable.issued_at is None else deliverable.issued_at.isoformat(),
        "folder_link": deliverable.folder_link,
        "permissions": {
            "can_edit": view.permissions.can_edit,
            "actions": list(view.permissions.actions),
        },
    }


def _not_found(error: ProjectNotFound | DeliverableNotFound) -> HTTPException:
    return HTTPException(404, detail={"code": error.code, "message": error.message})


def _rejection(error: Any) -> HTTPException:
    detail: dict[str, Any] = {"code": error.code, "message": error.message}
    if hasattr(error, "details"):
        detail.update(error.details())
    return HTTPException(_STATUS.get(type(error), 422), detail=detail)


@router.get("")
def list_deliverables(code: str, context: Context, open_unit: ReadUnit) -> list[dict]:
    try:
        with open_unit(context) as reader:
            views = reader.read(context, code)
    except ProjectNotFound as error:
        raise _not_found(error) from error
    return [_deliverable_json(view) for view in views]


@router.post("", status_code=201)
def create_deliverable(code: str, body: dict, context: Context, open_unit: CreateUnit) -> dict:
    try:
        with open_unit(context) as writer:
            result = writer.execute(context, code, body)
    except ProjectNotFound as error:
        raise _not_found(error) from error
    # The transaction has already committed: the rejection is audited before responding.
    if result.error is not None:
        raise _rejection(result.error)
    return _deliverable_json(result.deliverable)


@router.patch("/{deliverable_id}")
def edit_deliverable(
    code: str, deliverable_id: str, body: dict, context: Context, open_unit: EditUnit
) -> dict:
    try:
        with open_unit(context) as writer:
            result = writer.execute(context, code, deliverable_id, body)
    except (ProjectNotFound, DeliverableNotFound) as error:
        raise _not_found(error) from error
    if result.error is not None:
        raise _rejection(result.error)
    return _deliverable_json(result.deliverable)


@router.post("/{deliverable_id}/transitions")
def transition_deliverable(
    code: str, deliverable_id: str, body: dict, context: Context, open_unit: TransitionUnit
) -> dict:
    try:
        with open_unit(context) as writer:
            result = writer.execute(context, code, deliverable_id, body.get("action"))
    except (ProjectNotFound, DeliverableNotFound) as error:
        raise _not_found(error) from error
    if result.error is not None:
        raise _rejection(result.error)
    return _deliverable_json(result.deliverable)

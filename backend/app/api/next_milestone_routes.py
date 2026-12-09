"""Next milestone routes (RGB-11): read and change a project's next milestone and its date."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import RootModel

from backend.app.api.dependencies import (
    NextMilestoneUnitOfWork,
    next_milestone_unit_of_work,
    request_context,
)
from backend.app.lifecycle.application.next_milestone_service import MilestoneView
from backend.app.lifecycle.domain.errors import NoAuthority, ProjectNotFound
from backend.app.study.domain.context import RequestContext

router = APIRouter(prefix="/api/projects", tags=["next-milestone"])

Context = Annotated[RequestContext, Depends(request_context)]
Unit = Annotated[NextMilestoneUnitOfWork, Depends(next_milestone_unit_of_work)]


# Values are typed as Any on purpose: the domain is the single place that validates them, so
# every bad type answers with the same `required_field` / `invalid_field` error and is audited.
class MilestoneInput(RootModel[dict[str, Any]]):
    pass


def _view_json(view: MilestoneView) -> dict[str, Any]:
    return {
        "name": view.name,
        "due_on": None if view.due_on is None else view.due_on.isoformat(),
        "can_edit": view.can_edit,
    }


def _not_found(error: ProjectNotFound) -> HTTPException:
    return HTTPException(404, detail={"code": error.code, "message": str(error)})


@router.get("/{code}/next-milestone")
def get_next_milestone(code: str, context: Context, open_unit: Unit) -> dict:
    try:
        with open_unit(context) as service:
            view = service.read(context, code)
    except ProjectNotFound as error:
        raise _not_found(error) from error
    return _view_json(view)


@router.put("/{code}/next-milestone")
def set_next_milestone(code: str, body: MilestoneInput, context: Context, open_unit: Unit) -> dict:
    data = body.root
    try:
        with open_unit(context) as service:
            result = service.change(context, code, data.get("name"), data.get("due_on"))
    except ProjectNotFound as error:
        raise _not_found(error) from error
    # The transaction has already committed: the rejection is audited before responding.
    if result.error is not None:
        error = result.error
        raise HTTPException(
            403 if isinstance(error, NoAuthority) else 422,
            detail={"code": error.code, "message": error.message, **error.details()},
        )
    return _view_json(result.view)

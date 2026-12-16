"""Risk and issue routes (RGB-39): the project's risk register.

Reading is open to any member of the study; every write needs an edition of the project
(decided by the central policy, in the use cases). A cross-data alert only proposes a risk:
a person accepts or dismisses it. No AI path exists here.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from backend.app.api.dependencies import (
    CreateRiskUnitOfWork,
    EditRiskUnitOfWork,
    ListRisksUnitOfWork,
    ProposeRiskUnitOfWork,
    TransitionRiskUnitOfWork,
    create_risk_unit_of_work,
    edit_risk_unit_of_work,
    list_risks_unit_of_work,
    propose_risk_unit_of_work,
    request_context,
    transition_risk_unit_of_work,
)
from backend.app.risks.application.view import RiskResult, RiskView
from backend.app.risks.domain.errors import (
    AlertAlreadyProposed,
    Forbidden,
    InvalidTransition,
    ProjectNotFound,
    RiskError,
    RiskLocked,
    RiskNotFound,
)
from backend.app.study.domain.context import RequestContext

router = APIRouter(prefix="/api/projects/{code}/risks", tags=["risks"])

Context = Annotated[RequestContext, Depends(request_context)]
ReadUnit = Annotated[ListRisksUnitOfWork, Depends(list_risks_unit_of_work)]
CreateUnit = Annotated[CreateRiskUnitOfWork, Depends(create_risk_unit_of_work)]
ProposeUnit = Annotated[ProposeRiskUnitOfWork, Depends(propose_risk_unit_of_work)]
EditUnit = Annotated[EditRiskUnitOfWork, Depends(edit_risk_unit_of_work)]
TransitionUnit = Annotated[TransitionRiskUnitOfWork, Depends(transition_risk_unit_of_work)]

_STATUS = {
    Forbidden: 403,
    InvalidTransition: 409,
    RiskLocked: 409,
    AlertAlreadyProposed: 409,
}


def _risk_json(view: RiskView) -> dict[str, Any]:
    risk = view.risk
    return {
        "id": risk.id,
        "kind": risk.kind.value,
        "status": risk.status.value,
        "description": risk.description,
        "impact": risk.impact.value,
        "owner_id": risk.owner_id,
        "response": risk.response,
        "review_on": None if risk.review_on is None else risk.review_on.isoformat(),
        "origin_alert": risk.origin_alert,
        "dismissal_reason": risk.dismissal_reason,
        "from_risk_id": risk.from_risk_id,
        "issue_id": risk.issue_id,
        "version": risk.version,
        "permissions": {
            "can_edit": view.permissions.can_edit,
            "actions": list(view.permissions.actions),
        },
    }


def _not_found(error: RiskError) -> HTTPException:
    return HTTPException(404, detail={"code": error.code, "message": error.message})


def _rejection(error: RiskError) -> HTTPException:
    detail: dict[str, Any] = {"code": error.code, "message": error.message, **error.details()}
    return HTTPException(_STATUS.get(type(error), 422), detail=detail)


def _answer(result: RiskResult) -> dict[str, Any]:
    # The transaction has already committed: the rejection is audited before responding.
    if result.error is not None:
        raise _rejection(result.error)
    return _risk_json(result.risk)


@router.get("")
def list_risks(code: str, context: Context, open_unit: ReadUnit) -> list[dict]:
    try:
        with open_unit(context) as reader:
            views = reader.read(context, code)
    except ProjectNotFound as error:
        raise _not_found(error) from error
    return [_risk_json(view) for view in views]


@router.post("", status_code=201)
def create_risk(code: str, body: dict, context: Context, open_unit: CreateUnit) -> dict:
    try:
        with open_unit(context) as writer:
            result = writer.execute(context, code, body)
    except ProjectNotFound as error:
        raise _not_found(error) from error
    return _answer(result)


@router.post("/from-alert", status_code=201)
def propose_risk(code: str, body: dict, context: Context, open_unit: ProposeUnit) -> dict:
    try:
        with open_unit(context) as writer:
            result = writer.execute(context, code, body)
    except ProjectNotFound as error:
        raise _not_found(error) from error
    return _answer(result)


@router.patch("/{risk_id}")
def edit_risk(code: str, risk_id: str, body: dict, context: Context, open_unit: EditUnit) -> dict:
    try:
        with open_unit(context) as writer:
            result = writer.execute(context, code, risk_id, body)
    except (ProjectNotFound, RiskNotFound) as error:
        raise _not_found(error) from error
    return _answer(result)


@router.post("/{risk_id}/transitions")
def transition_risk(
    code: str, risk_id: str, body: dict, context: Context, open_unit: TransitionUnit
) -> dict:
    try:
        with open_unit(context) as writer:
            result = writer.execute(context, code, risk_id, body.get("action"), body.get("reason"))
    except (ProjectNotFound, RiskNotFound) as error:
        raise _not_found(error) from error
    return _answer(result)

"""Approved decision routes (RGB-39): the project's decision register.

Reading is open to any member of the study; recording (or superseding) needs an edition of the
project. Decisions are immutable: there is no PATCH, PUT nor DELETE. No AI path exists here.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from backend.app.api.dependencies import (
    ListDecisionsUnitOfWork,
    RecordDecisionUnitOfWork,
    list_decisions_unit_of_work,
    record_decision_unit_of_work,
    request_context,
)
from backend.app.risks.application.view import DecisionView
from backend.app.risks.domain.errors import (
    DecisionAlreadySuperseded,
    DecisionNotFound,
    Forbidden,
    ProjectNotFound,
    RiskError,
)
from backend.app.study.domain.context import RequestContext

router = APIRouter(prefix="/api/projects/{code}/decisions", tags=["decisions"])

Context = Annotated[RequestContext, Depends(request_context)]
ReadUnit = Annotated[ListDecisionsUnitOfWork, Depends(list_decisions_unit_of_work)]
RecordUnit = Annotated[RecordDecisionUnitOfWork, Depends(record_decision_unit_of_work)]

_STATUS = {Forbidden: 403, DecisionAlreadySuperseded: 409}


def _decision_json(view: DecisionView) -> dict[str, Any]:
    decision = view.decision
    return {
        "id": decision.id,
        "summary": decision.summary,
        "decided_by": decision.decided_by,
        "decided_on": decision.decided_on.isoformat(),
        "recorded_by": decision.recorded_by,
        "supersedes": decision.supersedes,
        "superseded_by": decision.superseded_by,
        "permissions": {"can_supersede": view.can_supersede},
    }


def _not_found(error: RiskError) -> HTTPException:
    return HTTPException(404, detail={"code": error.code, "message": error.message})


def _rejection(error: RiskError) -> HTTPException:
    detail: dict[str, Any] = {"code": error.code, "message": error.message, **error.details()}
    return HTTPException(_STATUS.get(type(error), 422), detail=detail)


@router.get("")
def list_decisions(code: str, context: Context, open_unit: ReadUnit) -> list[dict]:
    try:
        with open_unit(context) as reader:
            views = reader.read(context, code)
    except ProjectNotFound as error:
        raise _not_found(error) from error
    return [_decision_json(view) for view in views]


@router.post("", status_code=201)
def record_decision(code: str, body: dict, context: Context, open_unit: RecordUnit) -> dict:
    try:
        with open_unit(context) as writer:
            result = writer.execute(context, code, body)
    except (ProjectNotFound, DecisionNotFound) as error:
        raise _not_found(error) from error
    # The transaction has already committed: the rejection is audited before responding.
    if result.error is not None:
        raise _rejection(result.error)
    return _decision_json(result.decision)

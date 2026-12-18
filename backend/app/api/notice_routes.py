"""GET /api/notices: the caller's notices of overdue pauses (RGB-21). Read only, open to any
person of the study; the use case keeps to the notices the person may act on."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from backend.app.api.dependencies import (
    NoticesUnitOfWork,
    notices_unit_of_work,
    request_context,
)
from backend.app.study.domain.context import RequestContext
from backend.app.timing.domain.notice import PauseOverdueNotice

router = APIRouter(prefix="/api/notices", tags=["notices"])

Context = Annotated[RequestContext, Depends(request_context)]
Unit = Annotated[NoticesUnitOfWork, Depends(notices_unit_of_work)]


def _notice_json(notice: PauseOverdueNotice) -> dict:
    return {
        "kind": notice.kind,
        "project_code": notice.project_code,
        "project_name": notice.project_name,
        "phase": notice.phase,
        "reason": notice.reason.value,
        "expected_resumption": notice.expected_resumption.isoformat(),
        "days_overdue": notice.days_overdue,
    }


@router.get("")
def get_notices(context: Context, open_unit: Unit) -> dict:
    with open_unit(context) as notices:
        answer = notices.execute(context)
    return {"notices": [_notice_json(n) for n in answer.notices], "count": answer.count}

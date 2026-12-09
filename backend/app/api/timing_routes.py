"""Timing route (RGB-23 B): the full timing of a project, read only.

Same read access as `GET /api/projects/{code}/pauses`: any member of the study, under RLS.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException

from backend.app.api.dependencies import TimingUnitOfWork, request_context, timing_unit_of_work
from backend.app.study.domain.context import RequestContext
from backend.app.timing.domain.errors import ProjectNotFound, TimingNotAvailable
from backend.app.timing.domain.project_timing import ProjectTiming

router = APIRouter(prefix="/api/projects", tags=["timing"])

Context = Annotated[RequestContext, Depends(request_context)]
Unit = Annotated[TimingUnitOfWork, Depends(timing_unit_of_work)]


def _weeks(weeks: Decimal) -> float:
    return float(weeks)


def _day(day: date | None) -> str | None:
    return None if day is None else day.isoformat()


def _timing_json(timing: ProjectTiming) -> dict[str, Any]:
    active = timing.active_pause
    return {
        "code": timing.code,
        "current_phase": timing.current_phase,
        "phases": [
            {
                "phase": p.phase,
                "planned_weeks": p.planned_weeks,
                "active_weeks": _weeks(p.active_weeks),
                "paused_weeks": _weeks(p.paused_weeks),
            }
            for p in timing.phases
        ],
        "pauses": [
            {
                "from": _day(p.started_on),
                "to": _day(p.resumed_on),
                "phase": p.phase,
                "reason": p.reason.value,
                "weeks": _weeks(p.weeks),
            }
            for p in timing.pauses
        ],
        "active_pause": None
        if active is None
        else {
            "from": _day(active.started_on),
            "reason": active.reason.value,
            "expected_resumption": _day(active.expected_resumption),
        },
        "total_active_weeks": _weeks(timing.total_active_weeks),
        "total_planned_weeks": timing.total_planned_weeks,
        "total_paused_weeks": _weeks(timing.total_paused_weeks),
        "calendar_weeks": _weeks(timing.calendar_weeks),
        "deviation_weeks": _weeks(timing.deviation_weeks),
    }


@router.get("/{code}/timing")
def get_timing(code: str, context: Context, open_unit: Unit) -> dict:
    try:
        with open_unit(context) as use_case:
            timing = use_case.execute(code)
    except (ProjectNotFound, TimingNotAvailable) as error:
        raise HTTPException(404, detail={"code": error.code, "message": str(error)}) from error
    return _timing_json(timing)

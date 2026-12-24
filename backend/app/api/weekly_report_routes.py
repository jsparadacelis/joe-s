"""Weekly report routes (RGB-42): generate the draft of the current week and read the reports.

Generating only proposes a text: no route here changes a project. The names and the title of the
next milestone are added here, by code; they were never sent to the model.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, StrictBool

from backend.app.api.dependencies import (
    GenerateWeeklyReportBuilder,
    WeeklyReportsUnitOfWork,
    generate_weekly_report_builder,
    request_context,
    weekly_reports_unit_of_work,
)
from backend.app.study.domain.context import RequestContext
from backend.app.weekly_report.application.read_weekly_reports import ReportView
from backend.app.weekly_report.domain.errors import (
    AiNotConfigured,
    AiUnavailable,
    DraftNotAccepted,
    InvalidWeek,
    ReportNotFound,
    WeeklyReportError,
)
from backend.app.weekly_report.domain.report import WeeklyReport

router = APIRouter(prefix="/api/weekly-reports", tags=["weekly-reports"])

Context = Annotated[RequestContext, Depends(request_context)]
Builder = Annotated[GenerateWeeklyReportBuilder, Depends(generate_weekly_report_builder)]
ReadUnit = Annotated[WeeklyReportsUnitOfWork, Depends(weekly_reports_unit_of_work)]

_CONFLICT = 409
_STATUS = {
    ReportNotFound: 404,
    InvalidWeek: 422,
    DraftNotAccepted: 502,
    AiUnavailable: 503,
    AiNotConfigured: 503,
}


class GenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    replace: StrictBool = False


def _http_error(error: WeeklyReportError) -> HTTPException:
    status = _STATUS.get(type(error), _CONFLICT)
    return HTTPException(status, detail={"code": error.code, "message": error.message})


@router.post("", status_code=201)
def generate_report(
    context: Context,
    build: Builder,
    open_unit: ReadUnit,
    response: Response,
    body: GenerateRequest | None = None,
) -> dict:
    try:
        report = build(context).execute(context, replace=body is not None and body.replace)
    except WeeklyReportError as error:
        raise _http_error(error) from None
    if report.version > 1:
        response.status_code = 200
    with open_unit(context) as reader:
        return _full(reader.view(report))


@router.get("")
def list_reports(context: Context, open_unit: ReadUnit) -> list[dict]:
    with open_unit(context) as reader:
        return [_summary(report) for report in reader.all(context)]


@router.get("/{week_start}")
def get_report(week_start: str, context: Context, open_unit: ReadUnit) -> dict:
    try:
        with open_unit(context) as reader:
            return _full(reader.one(context, week_start))
    except WeeklyReportError as error:
        raise _http_error(error) from None


def _summary(report: WeeklyReport) -> dict[str, Any]:
    return {
        "week_start": report.week_start.isoformat(),
        "status": report.status,
        "version": report.version,
        "generated_at": report.generated_at.isoformat(),
    }


def _full(view: ReportView) -> dict[str, Any]:
    report, content = view.report, view.report.content

    def named(entry: Mapping[str, Any]) -> dict[str, Any]:
        text = view.texts.get(entry["project_code"])
        return {
            "project_code": entry["project_code"],
            "project_name": None if text is None else text.name,
            "next_milestone": None if text is None else text.next_milestone,
            **{key: value for key, value in entry.items() if key != "project_code"},
        }

    return {
        **_summary(report),
        "run": {
            "id": report.run_id,
            "instructions_version": report.instructions_version,
            "model": report.model,
        },
        "summary": content["summary"],
        "sections": {
            section: [named(item) for item in items]
            for section, items in content["sections"].items()
        },
        "unavailable": [named(entry) for entry in content["unavailable"]],
        "omitted": [named(entry) for entry in content["omitted"]],
    }

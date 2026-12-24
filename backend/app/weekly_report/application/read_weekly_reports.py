"""Read the weekly reports (RGB-42), with the same authority as generating them. Read only."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from backend.app.access.application.guard import require
from backend.app.access.domain.actions import Action
from backend.app.study.domain.context import RequestContext
from backend.app.tasks.domain.commitment import parse_week_start
from backend.app.tasks.domain.errors import InvalidField
from backend.app.weekly_report.domain.errors import InvalidWeek, ReportNotFound
from backend.app.weekly_report.domain.ports import WeeklyReports
from backend.app.weekly_report.domain.report import ProjectText, WeeklyReport


@dataclass(frozen=True)
class ReportView:
    """A report and what the server adds to it: the current names and milestones, by code."""

    report: WeeklyReport
    texts: Mapping[str, ProjectText]


class ReadWeeklyReports:
    def __init__(self, reports: WeeklyReports) -> None:
        self._reports = reports

    def one(self, context: RequestContext, week_start: str) -> ReportView:
        require(context, Action.MANAGE_WEEKLY_REPORT)
        try:
            week = parse_week_start("week_start", week_start)
        except InvalidField:
            raise InvalidWeek() from None
        report = self._reports.get(week)
        if report is None:
            raise ReportNotFound()
        return self.view(report)

    def all(self, context: RequestContext) -> list[WeeklyReport]:
        require(context, Action.MANAGE_WEEKLY_REPORT)
        return self._reports.list()

    def view(self, report: WeeklyReport) -> ReportView:
        return ReportView(report, self._reports.project_texts(_codes(report.content)))


def _codes(content: Mapping[str, Any]) -> list[str]:
    mentioned = [item for items in content["sections"].values() for item in items]
    mentioned += [*content["unavailable"], *content["omitted"]]
    return sorted({item["project_code"] for item in mentioned})

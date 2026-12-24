"""Reading the reports (RGB-42): same roles as generating; the server adds the names by code."""

from unittest.mock import create_autospec

import pytest

from backend.app.access.domain.errors import NotPermitted
from backend.app.study.domain.context import Role
from backend.app.weekly_report.application.read_weekly_reports import ReadWeeklyReports
from backend.app.weekly_report.domain.errors import InvalidWeek, ReportNotFound
from backend.app.weekly_report.domain.ports import WeeklyReports
from backend.app.weekly_report.domain.report import ProjectText, WeeklyReport
from backend.tests.weekly_report.support import CODE, NOW, OTHER, WEEK, a_context

REPORT = WeeklyReport(
    week_start=WEEK,
    status="draft",
    version=1,
    content={
        "summary": "Hay 1 proyecto en riesgo.",
        "sections": {"at_risk": [{"project_code": CODE, "text": "En rojo."}], "pauses": []},
        "unavailable": [
            {"project_code": OTHER, "fields": ["semáforo"], "text": "No disponible: semáforo."}
        ],
        "omitted": [{"section": "pauses", "project_code": OTHER}],
    },
    run_id="run-1",
    generated_at=NOW,
    instructions_version="weekly-report/1",
    model="claude-opus-5-6",
)


@pytest.fixture
def reports():
    simulated = create_autospec(WeeklyReports, spec_set=True, instance=True)
    simulated.get.return_value = REPORT
    simulated.list.return_value = [REPORT]
    simulated.project_texts.return_value = {CODE: ProjectText("Casa (sample)", "Licencia (sample)")}
    return simulated


def test_the_names_and_milestones_are_added_by_code(reports):
    view = ReadWeeklyReports(reports).one(a_context(), "2026-12-21")

    assert view.report == REPORT
    assert view.texts[CODE] == ProjectText("Casa (sample)", "Licencia (sample)")
    reports.project_texts.assert_called_once_with([CODE, OTHER])


@pytest.mark.parametrize("week", ["2026-12-22", "2026-13-01", "x", ""])
def test_a_week_is_identified_by_its_monday(reports, week):
    with pytest.raises(InvalidWeek):
        ReadWeeklyReports(reports).one(a_context(), week)


def test_a_week_without_report_is_not_found(reports):
    reports.get.return_value = None

    with pytest.raises(ReportNotFound):
        ReadWeeklyReports(reports).one(a_context(), "2026-12-21")


def test_the_list_has_every_report(reports):
    assert ReadWeeklyReports(reports).all(a_context()) == [REPORT]


@pytest.mark.parametrize("role", [r for r in Role if r not in (Role.PARTNER, Role.DIRECTOR)])
def test_other_roles_read_nothing(reports, role):
    with pytest.raises(NotPermitted):
        ReadWeeklyReports(reports).one(a_context(role), "2026-12-21")
    with pytest.raises(NotPermitted):
        ReadWeeklyReports(reports).all(a_context(role))

    reports.get.assert_not_called()
    reports.list.assert_not_called()

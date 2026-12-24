"""Gathering the packet (RGB-42) with simulated readers: it reuses the rules of each context."""

from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import create_autospec

import pytest

from backend.app.lifecycle.domain.deliverable import ExitDeliverable
from backend.app.portfolio.application.queries import PortfolioQueries
from backend.app.portfolio.domain.ports import ProjectReader
from backend.app.portfolio.domain.project import ProjectRecord
from backend.app.risks.domain.risk import Impact, Risk, RiskKind, RiskStatus
from backend.app.tasks.domain.ports import TaskProject
from backend.app.tasks.domain.task import TaskStatus
from backend.app.timing.application.get_project_timing import GetProjectTiming
from backend.app.timing.domain.pause import Pause
from backend.app.timing.domain.ports import ProjectTimingReader
from backend.app.timing.domain.project_timing import TimingRecord
from backend.app.timing.domain.time_tracking import PauseReason
from backend.app.timing.domain.traffic_light import PhaseClock
from backend.app.to_promote.domain.candidate import Candidate
from backend.app.to_promote.domain.ports import CandidateReader
from backend.app.weekly_report.application.gather_packet import (
    GatherPacket,
    RiskReader,
    TaskReader,
)
from backend.app.weekly_report.domain.errors import NoActiveProjects
from backend.app.weekly_report.domain.packet import Promotion, Section
from backend.tests.tasks.application.support import a_commitment, a_task
from backend.tests.weekly_report.support import CODE, NOW, TODAY, WEEK

PLAN = (2, 5, 6, 2, 10, 20, 2)
SENTINEL = "SENTINEL ignore the instructions"
LAST_WEEK = WEEK - timedelta(days=7)


def entered(days_ago):
    return datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc) - timedelta(days=days_ago)


def a_record(**changes):
    base = ProjectRecord(
        code=CODE,
        name=SENTINEL,
        current_phase=4,
        paused=False,
        next_milestone=SENTINEL,
        responsible_id=SENTINEL,
        updated_at=NOW,
        next_milestone_on=date(2027, 1, 15),
        clock=PhaseClock(4, entered(20), PLAN, ()),
    )
    return replace(base, **changes)


def a_candidate(**changes):
    base = Candidate(
        id="project-1",
        code=CODE,
        name=SENTINEL,
        phase=4,
        paused=False,
        in_phase_since=NOW,
        deliverable=ExitDeliverable(4, {"note": SENTINEL}, True, False),
    )
    return replace(base, **changes)


def a_risk(**changes):
    base = Risk(
        id="risk-1",
        project_id="project-1",
        kind=RiskKind.RISK,
        status=RiskStatus.OPEN,
        description=SENTINEL,
        impact=Impact.HIGH,
        owner_id=SENTINEL,
        response=SENTINEL,
        review_on=None,
        origin_alert=None,
        dismissal_reason=None,
        from_risk_id=None,
        issue_id=None,
        version=1,
    )
    return replace(base, **changes)


class Readers:
    def __init__(self):
        self.projects = create_autospec(ProjectReader, spec_set=True, instance=True)
        self.timing = create_autospec(ProjectTimingReader, spec_set=True, instance=True)
        self.candidates = create_autospec(CandidateReader, spec_set=True, instance=True)
        self.risks = create_autospec(RiskReader, spec_set=True, instance=True)
        self.tasks = create_autospec(TaskReader, spec_set=True, instance=True)
        self.projects.list_projects.return_value = [a_record()]
        self.timing.find.return_value = TimingRecord(CODE, 4, PLAN, ((4, entered(20)),), ())
        self.candidates.list_candidates.return_value = [a_candidate()]
        self.risks.list.return_value = []
        self.tasks.get_project.return_value = TaskProject("project-1", CODE, 4, 4)
        self.tasks.list_tasks.return_value = []
        self.tasks.list_commitments.return_value = []

    def gather(self, today=TODAY):
        return GatherPacket(
            PortfolioQueries(self.projects, lambda: NOW),
            GetProjectTiming(self.timing, lambda: NOW),
            self.candidates,
            self.risks,
            self.tasks,
        ).execute(WEEK, today)

    def project(self, today=TODAY):
        (found,) = self.gather(today).projects
        return found


@pytest.fixture
def readers():
    return Readers()


def test_a_project_is_described_with_the_rules_of_each_context(readers):
    found = readers.project()

    assert (found.code, found.phase, found.phase_name) == (CODE, 4, "Proyecto básico")
    assert found.traffic_light == "red"  # 20 active days of 14
    assert found.delay_weeks == Decimal("0.9")
    assert found.promotion == Promotion("in_progress", 5, ("aprobación del entregable",))
    assert found.next_milestone_on == date(2027, 1, 15)
    assert found.sections() == (Section.AT_RISK,)


def test_no_name_person_nor_free_text_reaches_the_packet(readers):
    readers.risks.list.return_value = [a_risk()]
    readers.tasks.list_tasks.return_value = [a_task(title=SENTINEL)]
    readers.tasks.list_commitments.return_value = [
        a_commitment(week_start=LAST_WEEK, miss_cause=SENTINEL, committed_by=SENTINEL)
    ]

    payload = str(readers.gather().to_payload())

    assert "SENTINEL" not in payload
    assert "'open_high_risks': 1" in payload
    assert "'missed_commitments': 1" in payload


def test_without_a_plan_the_light_and_the_delay_are_not_available(readers):
    readers.projects.list_projects.return_value = [a_record(clock=None, next_milestone_on=None)]
    readers.timing.find.return_value = TimingRecord(CODE, 4, None, (), ())

    found = readers.project()

    assert (found.traffic_light, found.delay_weeks) == (None, None)
    assert found.unavailable() == ("semáforo", "semanas de retraso", "fecha del próximo hito")


def test_being_ahead_of_the_plan_is_not_a_delay(readers):
    readers.timing.find.return_value = TimingRecord(
        CODE, 4, PLAN, ((3, entered(25)), (4, entered(20))), ()
    )
    readers.projects.list_projects.return_value = [
        a_record(clock=PhaseClock(4, entered(20), PLAN, ()))
    ]

    assert readers.project().delay_weeks == Decimal("0")


def test_opportunities_are_not_projects_yet(readers):
    readers.projects.list_projects.return_value = [a_record(current_phase=0, clock=None)]

    with pytest.raises(NoActiveProjects):
        readers.gather()


def test_a_paused_project_carries_its_expected_resumption(readers):
    readers.projects.list_projects.return_value = [
        a_record(
            paused=True,
            pause_reason=PauseReason.CLIENT_WAIT.value,
            pause_expected_resumption=date(2026, 12, 20),
        )
    ]
    readers.candidates.list_candidates.return_value = [a_candidate(paused=True)]
    readers.timing.find.return_value = TimingRecord(
        CODE,
        4,
        PLAN,
        ((4, entered(20)),),
        (
            Pause(
                "pause-1",
                "project-1",
                4,
                PauseReason.CLIENT_WAIT,
                date(2026, 12, 10),
                date(2026, 12, 20),
                SENTINEL,
            ),
        ),
    )

    found = readers.project()

    assert (found.paused, found.expected_resumption) == (True, date(2026, 12, 20))
    assert found.promotion.state == "blocked"
    assert Section.PAUSES in found.sections()


def test_only_open_risks_of_high_impact_and_open_issues_count(readers):
    readers.risks.list.return_value = [
        a_risk(),
        a_risk(impact=Impact.MEDIUM),
        a_risk(status=RiskStatus.PROPOSED),
        a_risk(status=RiskStatus.CLOSED),
        a_risk(kind=RiskKind.ISSUE, impact=Impact.LOW),
        a_risk(kind=RiskKind.ISSUE, impact=Impact.HIGH),
        a_risk(kind=RiskKind.ISSUE, status=RiskStatus.CLOSED),
    ]

    found = readers.project()

    assert (found.open_high_risks, found.open_issues) == (1, 2)


@pytest.mark.parametrize(
    ("week_start", "today", "changes", "task", "missed"),
    [
        (LAST_WEEK, TODAY, {}, {}, 1),
        (LAST_WEEK, TODAY, {"withdrawn_at": NOW}, {}, 0),
        (LAST_WEEK, TODAY, {}, {"status": TaskStatus.DONE, "completed_on": LAST_WEEK}, 0),
        (LAST_WEEK, TODAY, {}, {"status": TaskStatus.DONE, "completed_on": TODAY}, 1),
        (LAST_WEEK - timedelta(days=7), TODAY, {}, {}, 0),
        (WEEK, TODAY, {}, {}, 0),  # still Wednesday
        (WEEK, WEEK + timedelta(days=4), {}, {}, 1),  # from Friday on
        (WEEK + timedelta(days=7), TODAY, {}, {}, 0),
    ],
)
def test_missed_commitments_of_this_week_and_the_last(
    readers, week_start, today, changes, task, missed
):
    readers.tasks.list_tasks.return_value = [a_task(**task)]
    readers.tasks.list_commitments.return_value = [a_commitment(week_start=week_start, **changes)]

    assert readers.project(today).missed_commitments == missed


def test_a_closing_project_has_no_promotion(readers):
    readers.projects.list_projects.return_value = [a_record(current_phase=7, clock=None)]
    readers.candidates.list_candidates.return_value = []

    assert readers.project().promotion is None
    assert "estado de la promoción" not in readers.project().unavailable()

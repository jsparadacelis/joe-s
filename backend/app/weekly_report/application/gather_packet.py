"""Gather this week's packet (RGB-42). Read only.

Nothing is decided here again: the traffic light and the delay come from `timing` (through the
portfolio), the state of the promotion from `to_promote`, and what counts as a risk, an issue or
a missed commitment from the types of `risks` and `tasks`.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Protocol

from backend.app.lifecycle.domain.phases import next_phase, phase_definition
from backend.app.portfolio.application.queries import PortfolioEntry, PortfolioQueries
from backend.app.risks.domain.risk import Impact, Risk, RiskKind, RiskStatus
from backend.app.tasks.domain.commitment import Commitment, can_record_cause
from backend.app.tasks.domain.ports import TaskProject
from backend.app.tasks.domain.task import Task
from backend.app.timing.application.get_project_timing import GetProjectTiming
from backend.app.timing.domain.errors import ProjectNotFound, TimingNotAvailable
from backend.app.timing.domain.time_tracking import FIRST_PLANNED_PHASE
from backend.app.to_promote.application.missing import missing_for
from backend.app.to_promote.domain.candidate import Candidate
from backend.app.to_promote.domain.ports import CandidateReader
from backend.app.to_promote.domain.readiness import assess
from backend.app.weekly_report.domain.errors import NoActiveProjects
from backend.app.weekly_report.domain.packet import Packet, ProjectFacts, Promotion

_PAUSED = "paused"


class RiskReader(Protocol):
    """The read side of the risk register; nothing here can write to it."""

    def list(self, project_id: str) -> list[Risk]: ...


class TaskReader(Protocol):
    """The read side of the task board; nothing here can write to it."""

    def get_project(self, code: str) -> TaskProject | None: ...

    def list_tasks(self, project_id: str) -> list[Task]: ...

    def list_commitments(self, project_id: str) -> list[Commitment]: ...


class GatherPacket:
    def __init__(
        self,
        portfolio: PortfolioQueries,
        timing: GetProjectTiming,
        candidates: CandidateReader,
        risks: RiskReader,
        tasks: TaskReader,
    ) -> None:
        self._portfolio = portfolio
        self._timing = timing
        self._candidates = candidates
        self._risks = risks
        self._tasks = tasks

    def execute(self, week_start: date, today: date) -> Packet:
        """The started projects the study still pursues, with or without all their data."""
        started = [e for e in self._portfolio.portfolio().entries if e.phase >= FIRST_PLANNED_PHASE]
        if not started:
            raise NoActiveProjects()
        candidates = {c.code: c for c in self._candidates.list_candidates()}
        return Packet(
            week_start=week_start,
            as_of=today,
            projects=tuple(
                self._facts(entry, candidates.get(entry.code), week_start, today)
                for entry in started
            ),
        )

    def _facts(
        self, entry: PortfolioEntry, candidate: Candidate | None, week_start: date, today: date
    ) -> ProjectFacts:
        project = self._tasks.get_project(entry.code)
        risks = [] if project is None else self._risks.list(project.id)
        open_items = [risk for risk in risks if risk.status is RiskStatus.OPEN]
        return ProjectFacts(
            code=entry.code,
            phase=entry.phase,
            phase_name=phase_definition(entry.phase).name,
            traffic_light=entry.traffic_light,
            delay_weeks=self._delay(entry.code),
            paused=entry.status == _PAUSED,
            expected_resumption=None if entry.pause is None else entry.pause.expected_resumption,
            promotion=_promotion(candidate, today),
            open_high_risks=sum(
                r.kind is RiskKind.RISK and r.impact is Impact.HIGH for r in open_items
            ),
            open_issues=sum(r.kind is RiskKind.ISSUE for r in open_items),
            next_milestone_on=entry.next_milestone_on,
            missed_commitments=0 if project is None else self._missed(project, week_start, today),
        )

    def _delay(self, code: str) -> Decimal | None:
        try:
            deviation = self._timing.execute(code).deviation_weeks
        except (TimingNotAvailable, ProjectNotFound):
            return None
        return max(deviation, Decimal(0))  # being ahead of the plan is not a delay

    def _missed(self, project: TaskProject, week_start: date, today: date) -> int:
        """Active commitments of this week or the last one, not fulfilled, once the week is
        far enough for the task board to ask for the reason."""
        tasks = {task.id: task for task in self._tasks.list_tasks(project.id)}
        weeks = (week_start - timedelta(days=7), week_start)
        return sum(
            commitment.active
            and commitment.week_start in weeks
            and can_record_cause(commitment.week_start, today)
            and not commitment.fulfilled_by(tasks[commitment.task_id])
            for commitment in self._tasks.list_commitments(project.id)
        )


def _promotion(candidate: Candidate | None, today: date) -> Promotion | None:
    following = None if candidate is None else next_phase(candidate.phase)
    if candidate is None or following is None:
        return None
    missing = missing_for(candidate)
    readiness = assess(
        phase=candidate.phase,
        paused=candidate.paused,
        expected_resumption=candidate.expected_resumption,
        missing=missing,
        today=today,
    )
    return Promotion(readiness.state.value, following, tuple(missing))

"""In-memory adapters of the risks context (RGB-39): risks and issues, decisions and the alerts
of the technical data.

They mirror `PostgresRisks`, `PostgresDecisions` and `TechnicalDataAlerts`: every adapter is
scoped to one study, ids that are not uuids find nothing, rows are listed in creation order (the
decisions, by decision date first), an issue links back to its risk through `from_risk_id` and a
decision can only be superseded once.
"""

from __future__ import annotations

import uuid
from dataclasses import replace

from backend.app.risks.domain.decision import DecisionRecord
from backend.app.risks.domain.errors import ProjectNotFound
from backend.app.risks.domain.ports import RiskProject
from backend.app.risks.domain.risk import AlertRef, Risk
from backend.app.risks.infrastructure.ids import is_uuid
from backend.app.technical_data.application.get_alerts import sheet_alerts
from backend.app.technical_data.domain.alerts import ProjectFacts
from backend.app.technical_data.domain.technical_data import TechnicalData
from backend.tests.support.in_memory import FakeDatabase, ProjectRow, RowRefused


class _StudyScoped:
    def __init__(self, db: FakeDatabase, study_id: str) -> None:
        self._db = db
        self._study_id = study_id

    def _own_project(self, project_id: str) -> ProjectRow | None:
        project = self._db.projects.get(project_id)
        if project is None or project.study_id != self._study_id:
            return None
        return project

    def get_project(self, code: str, *, lock: bool = False) -> RiskProject | None:
        project = self._db.project_by_code(self._study_id, code)
        if project is None:
            return None
        return RiskProject(project.id, project.code, project.current_phase)


class FakeRisks(_StudyScoped):
    def _with_issue(self, risk: Risk) -> Risk:
        issue = next(
            (other.id for other in self._db.risks.values() if other.from_risk_id == risk.id),
            None,
        )
        return replace(risk, issue_id=issue)

    def list(self, project_id: str) -> list[Risk]:
        if self._own_project(project_id) is None:
            return []
        return [self._with_issue(r) for r in self._db.risks.values() if r.project_id == project_id]

    def get(self, project_id: str, risk_id: str, *, lock: bool = False) -> Risk | None:
        if not is_uuid(risk_id) or self._own_project(project_id) is None:
            return None
        found = self._db.risks.get(risk_id)
        if found is None or found.project_id != project_id:
            return None
        return self._with_issue(found)

    def add(self, project_id: str, risk: Risk) -> Risk:
        if self._own_project(project_id) is None:
            raise ProjectNotFound(project_id)
        saved = replace(risk, id=str(uuid.uuid4()), project_id=project_id, issue_id=None)
        self._db.risks[saved.id] = saved
        return replace(risk, id=saved.id, project_id=project_id)

    def save(self, risk: Risk) -> None:
        stored = self._db.risks.get(risk.id)
        if stored is None or self._own_project(stored.project_id) is None:
            return
        # The kind, the origin and the links are written once, at creation.
        self._db.risks[risk.id] = replace(
            stored,
            status=risk.status,
            description=risk.description,
            impact=risk.impact,
            owner_id=risk.owner_id,
            response=risk.response,
            review_on=risk.review_on,
            dismissal_reason=risk.dismissal_reason,
            version=risk.version,
        )

    def is_member(self, member_id: str) -> bool:
        member = self._db.study_members.get(member_id) if is_uuid(member_id) else None
        if member is None:
            return False
        study_id, status = member
        return study_id == self._study_id and status != "revoked"

    def has_pending_alert(self, project_id: str, alert_code: str) -> bool:
        if self._own_project(project_id) is None:
            return False
        return any(
            risk.project_id == project_id
            and risk.origin_alert == alert_code
            and risk.status.value in ("proposed", "open")
            for risk in self._db.risks.values()
        )


class FakeDecisions(_StudyScoped):
    def _with_successor(self, decision: DecisionRecord) -> DecisionRecord:
        successor = next(
            (d.id for d in self._db.decisions.values() if d.supersedes == decision.id), None
        )
        return replace(decision, superseded_by=successor)

    def list(self, project_id: str) -> list[DecisionRecord]:
        if self._own_project(project_id) is None:
            return []
        found = [d for d in self._db.decisions.values() if d.project_id == project_id]
        return [self._with_successor(d) for d in sorted(found, key=lambda d: d.decided_on)]

    def get(
        self, project_id: str, decision_id: str, *, lock: bool = False
    ) -> DecisionRecord | None:
        if not is_uuid(decision_id) or self._own_project(project_id) is None:
            return None
        found = self._db.decisions.get(decision_id)
        if found is None or found.project_id != project_id:
            return None
        return self._with_successor(found)

    def add(self, project_id: str, decision: DecisionRecord) -> DecisionRecord:
        if self._own_project(project_id) is None:
            raise ProjectNotFound(project_id)
        if decision.supersedes is not None:
            superseded = self._db.decisions.get(decision.supersedes)
            if superseded is None or self._own_project(superseded.project_id) is None:
                raise RowRefused(decision.supersedes)  # foreign key within the study
            if any(d.supersedes == decision.supersedes for d in self._db.decisions.values()):
                raise RowRefused(decision.supersedes)  # `supersedes` is unique
        saved = replace(decision, id=str(uuid.uuid4()), project_id=project_id, superseded_by=None)
        self._db.decisions[saved.id] = saved
        return replace(decision, id=saved.id, project_id=project_id)


class FakeTechnicalDataAlerts(_StudyScoped):
    """The alerts recalculated from the saved technical data and the opportunity sheet."""

    def alerts_of(self, project_id: str) -> list[AlertRef]:
        if self._own_project(project_id) is None:
            sheet, facts = TechnicalData.from_rows([]), ProjectFacts(None, None)
        else:
            sheet = TechnicalData.from_rows(
                datum for (pid, _), datum in self._db.technical_data.items() if pid == project_id
            )
            opportunity = self._db.opportunities.get(project_id)
            facts = (
                ProjectFacts(None, None)
                if opportunity is None
                else ProjectFacts(opportunity["project_type"], opportunity["location"])
            )
        return [
            AlertRef(
                code=alert.code,
                severity=alert.severity.value,
                message=alert.message,
                suggestion=alert.suggestion,
            )
            for alert in sheet_alerts(sheet, facts)
        ]

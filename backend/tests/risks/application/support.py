"""Builders shared by the risk and decision use case tests (RGB-39)."""

from dataclasses import replace
from datetime import date

from backend.app.access.domain.project_roles import ProjectRole
from backend.app.audit.domain.event import Outcome
from backend.app.risks.domain.decision import DecisionRecord
from backend.app.risks.domain.ports import RiskProject
from backend.app.risks.domain.risk import AlertRef, Impact, Risk, RiskKind, RiskStatus
from backend.app.study.domain.context import RequestContext, Role

CODE = "PRY-2026-001"
PROJECT = RiskProject(id="project-1", code=CODE, current_phase=4)
EDITOR = frozenset({ProjectRole.PROJECT_DIRECTOR})
TODAY = date(2026, 12, 16)
OWNER = "member-1"
DESCRIPTION = "Retraso en la licencia municipal (sample)"
RESPONSE = "Pedir cita previa con el ayuntamiento (sample)"
RISK_DATA = {
    "kind": "risk",
    "description": DESCRIPTION,
    "impact": "high",
    "owner_id": OWNER,
    "response": RESPONSE,
    "review_on": "2027-01-15",
}
ALERT = AlertRef(
    code="pre_1980_building",
    severity="warning",
    message="Edificio anterior a 1980 (sample)",
    suggestion="Revisa la normativa de rehabilitación (sample)",
)
SUMMARY = "El cliente elige fachada ventilada (sample)"
DECIDED_BY = "Cliente (sample)"
DECISION_DATA = {"summary": SUMMARY, "decided_by": DECIDED_BY, "decided_on": "2026-12-10"}


def a_context(role=Role.PROJECT_DIRECTOR, user_id="demo-user"):
    return RequestContext(study_id="demo-study", user_id=user_id, role=role)


def a_risk(status=RiskStatus.OPEN, kind=RiskKind.RISK, version=1, **changes):
    risk = Risk(
        id="risk-1",
        project_id="project-1",
        kind=kind,
        status=status,
        description=DESCRIPTION,
        impact=Impact.HIGH,
        owner_id=OWNER,
        response=RESPONSE,
        review_on=date(2027, 1, 15),
        origin_alert=None,
        dismissal_reason=None,
        from_risk_id=None,
        issue_id=None,
        version=version,
    )
    return replace(risk, **changes)


def a_decision(**changes):
    decision = DecisionRecord(
        id="decision-1",
        project_id="project-1",
        summary=SUMMARY,
        decided_by=DECIDED_BY,
        decided_on=date(2026, 12, 10),
        recorded_by="demo-user",
        supersedes=None,
        superseded_by=None,
    )
    return replace(decision, **changes)


def events(audit_log, outcome=None):
    found = [call.args[0] for call in audit_log.record.call_args_list]
    return [event for event in found if outcome is None or event.outcome is outcome]


def rejected(audit_log):
    return events(audit_log, Outcome.REJECTED)

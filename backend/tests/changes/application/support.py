"""Builders shared by the change request use case and route tests (RGB-38)."""

from dataclasses import replace
from datetime import date

from backend.app.access.domain.project_roles import ProjectRole
from backend.app.audit.domain.event import Outcome
from backend.app.changes.domain.change_request import ChangeRequest, Impact, ImpactArea
from backend.app.changes.domain.ports import ChangeProject
from backend.app.changes.domain.status import ChangeStatus, DecisionMedium
from backend.app.study.domain.context import RequestContext, Role

CODE = "PRY-2026-001"
PROJECT = ChangeProject(id="project-1", code=CODE, current_phase=4)
CHANGE_ID = "change-request-1"
DELIVERABLE_ID = "33333333-3333-3333-3333-333333333333"
OTHER_DELIVERABLE_ID = "44444444-4444-4444-4444-444444444444"
LINK = "https://example.test/documents/basico"
DECIDED_ON = date(2026, 12, 15)
PROJECT_DIRECTOR = frozenset({ProjectRole.PROJECT_DIRECTOR})
ARCHITECT = frozenset({ProjectRole.ARCHITECT})
EDITORS = [
    "Socio",
    "Director",
    "Director de proyecto",
    "Líder técnico",
    "Arquitecto",
    "Colaborador de obra",
]
DECIDERS = ["Director de proyecto"]

IMPACT = {
    "scope": {"applies": True, "description": "Cambia el alcance (sample)."},
    "design": {"applies": False, "description": ""},
    "regulation": {"applies": False, "description": ""},
    "schedule": {"applies": True, "description": "Dos semanas más (sample)."},
    "documentation": {"applies": False, "description": ""},
}
DATA = {
    "origin": "Petición del promotor (sample)",
    "cause": "Cambio de la ordenanza (sample)",
    "description": "Se propone girar la fachada (sample).",
    "impact": IMPACT,
    "options": ["Mantener (sample)", "Girar (sample)"],
    "recommendation": "Girar (sample).",
    "decision": "",
    "affected_documents": [LINK, DELIVERABLE_ID],
}


def a_context(role=Role.PROJECT_DIRECTOR, user_id="demo-user"):
    return RequestContext(study_id="demo-study", user_id=user_id, role=role)


def a_change(status=ChangeStatus.PROPOSED, version=1, **changes):
    change = ChangeRequest(
        id=CHANGE_ID,
        project_id="project-1",
        origin=DATA["origin"],
        cause=DATA["cause"],
        description=DATA["description"],
        impact=Impact(
            scope=ImpactArea(True, "Cambia el alcance (sample)."),
            design=ImpactArea(False, ""),
            regulation=ImpactArea(False, ""),
            schedule=ImpactArea(True, "Dos semanas más (sample)."),
            documentation=ImpactArea(False, ""),
        ),
        options=("Mantener (sample)", "Girar (sample)"),
        recommendation=DATA["recommendation"],
        decision="",
        affected_documents=(LINK, DELIVERABLE_ID),
        status=status,
        version=version,
        decision_date=None,
        decision_medium=None,
        decided_by=None,
    )
    return replace(change, **changes)


def a_decided_change(status=ChangeStatus.APPROVED, version=3, **changes):
    return a_change(
        status,
        version,
        decision_date=DECIDED_ON,
        decision_medium=DecisionMedium.EMAIL,
        decided_by="project-director",
        **changes,
    )


def events(audit_log, outcome=None):
    found = [call.args[0] for call in audit_log.record.call_args_list]
    return [event for event in found if outcome is None or event.outcome is outcome]


def rejected(audit_log):
    return events(audit_log, Outcome.REJECTED)

"""Builders shared by the preliminary-package use case tests."""

from backend.app.access.domain.project_roles import ProjectRole
from backend.app.audit.domain.event import Outcome
from backend.app.preliminary.domain.ports import PackageProject
from backend.app.study.domain.context import RequestContext, Role

CODE = "PRY-2026-001"
EDITOR = frozenset({ProjectRole.PROJECT_DIRECTOR})
PROMOTER = frozenset({ProjectRole.PROJECT_DIRECTOR})
FIELDS = {
    "alternatives": ["Rehabilitation (sample)", "Two-storey extension (sample)"],
    "target_cost": 250000,
    "materiality_links": ["https://example.test/anteproyecto"],
    "client_approval": {"date": "2026-12-01", "registered_by": "demo-user"},
}


def a_context(role=Role.PROJECT_DIRECTOR, user_id="demo-user"):
    return RequestContext(study_id="demo-study", user_id=user_id, role=role)


def a_project(phase=3):
    return PackageProject(id="project-1", code=CODE, current_phase=phase)


def events(audit_log, outcome=None):
    found = [call.args[0] for call in audit_log.record.call_args_list]
    return [event for event in found if outcome is None or event.outcome is outcome]


def rejected(audit_log):
    return events(audit_log, Outcome.REJECTED)

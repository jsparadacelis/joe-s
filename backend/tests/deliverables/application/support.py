"""Builders shared by the deliverable use case tests."""

from dataclasses import replace
from datetime import datetime, timezone

from backend.app.access.domain.project_roles import ProjectRole
from backend.app.audit.domain.event import Outcome
from backend.app.deliverables.domain.deliverable import Deliverable, DocumentStatus
from backend.app.deliverables.domain.ports import DeliverableProject
from backend.app.study.domain.context import RequestContext, Role

CODE = "PRY-2026-001"
PROJECT = DeliverableProject(id="project-1", code=CODE, current_phase=4)
EDITOR = frozenset({ProjectRole.PROJECT_DIRECTOR})
TECHNICAL_LEAD = frozenset({ProjectRole.TECHNICAL_LEAD})
SIGNATORY = frozenset({ProjectRole.LICENSED_SIGNATORY})
AT = datetime(2026, 12, 16, 9, 0, tzinfo=timezone.utc)
NAME = "Memoria de proyecto básico (sample)"
LINK = "https://example.test/documents/basico"
DATA = {"name": NAME, "folder_link": LINK}


def a_context(role=Role.PROJECT_DIRECTOR, user_id="demo-user"):
    return RequestContext(study_id="demo-study", user_id=user_id, role=role)


def a_deliverable(status=DocumentStatus.DRAFT, version=1, **changes):
    deliverable = Deliverable(
        id="deliverable-1",
        project_id="project-1",
        name=NAME,
        phase=4,
        status=status,
        version=version,
        author="demo-user",
        reviewer=None,
        approver=None,
        signatory=None,
        issued_at=None,
        folder_link=LINK,
    )
    return replace(deliverable, **changes)


def events(audit_log, outcome=None):
    found = [call.args[0] for call in audit_log.record.call_args_list]
    return [event for event in found if outcome is None or event.outcome is outcome]


def rejected(audit_log):
    return events(audit_log, Outcome.REJECTED)

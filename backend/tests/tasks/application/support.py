"""Builders shared by the tasks use case tests (RGB-40)."""

from dataclasses import replace
from datetime import date, datetime, timezone

from backend.app.access.domain.project_roles import ProjectRole
from backend.app.audit.domain.event import Outcome
from backend.app.study.domain.context import RequestContext, Role
from backend.app.tasks.domain.commitment import Commitment
from backend.app.tasks.domain.ports import TaskProject
from backend.app.tasks.domain.task import Task, TaskStatus

CODE = "PRY-2026-001"
PROJECT = TaskProject(id="project-1", code=CODE, current_phase=4, wip_limit=2)
EDITOR = frozenset({ProjectRole.PROJECT_DIRECTOR})
WEEK = date(2026, 12, 14)  # Monday
TODAY = date(2026, 12, 16)  # Wednesday
NOW = datetime(2026, 12, 16, 10, 0, tzinfo=timezone.utc)
TITLE = "Revisar la memoria del proyecto (sample)"
REASON = "Ya no hace falta para el cliente (sample)"
CAUSE = "El cliente no envió la documentación (sample)"
ASSIGNEE = "member-1"


def a_context(role=Role.PROJECT_DIRECTOR, user_id="demo-user"):
    return RequestContext(study_id="demo-study", user_id=user_id, role=role)


def a_task(status=TaskStatus.TODO, version=1, **changes):
    task = Task(
        id="task-1",
        project_id="project-1",
        phase=4,
        title=TITLE,
        assignee_id=ASSIGNEE,
        status=status,
        discard_reason=None,
        completed_on=None,
        created_by="demo-user",
        version=version,
    )
    return replace(task, **changes)


def task_data(**changes):
    return {"title": TITLE, "assignee_id": ASSIGNEE, **changes}


def a_commitment(week_start=WEEK, version=1, **changes):
    commitment = Commitment(
        id="commitment-1",
        project_id="project-1",
        task_id="task-1",
        week_start=week_start,
        committed_by="demo-user",
        committed_at=datetime(2026, 12, 14, 9, 0, tzinfo=timezone.utc),
        withdrawn_at=None,
        miss_cause=None,
        cause_recorded_by=None,
        cause_recorded_at=None,
        version=version,
    )
    return replace(commitment, **changes)


def events(audit_log, outcome=None):
    found = [call.args[0] for call in audit_log.record.call_args_list]
    return [event for event in found if outcome is None or event.outcome is outcome]


def rejected(audit_log):
    return events(audit_log, Outcome.REJECTED)


def fixed_clock(moment=NOW):
    return lambda: moment

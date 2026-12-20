"""Builders shared by the municipal procedure use case tests (RGB-37)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timezone

from backend.app.access.domain.project_roles import ProjectRole
from backend.app.municipal.domain.ports import IssuedDeliverableRef, MunicipalProject
from backend.app.municipal.domain.procedure import (
    MunicipalProcedure,
    MunicipalStatus,
    Requirement,
    RequirementStatus,
    RequirementTask,
)
from backend.app.study.domain.context import RequestContext, Role
from backend.app.timing.domain.pause import Pause
from backend.app.timing.domain.time_tracking import PauseReason

CODE = "PRY-2026-001"
NOW = datetime(2026, 12, 16, 15, 0, tzinfo=timezone.utc)
TODAY = date(2026, 12, 16)
EXPECTED = date(2026, 12, 24)
RECEIVED = date(2026, 12, 10)
DUE = date(2026, 12, 24)
DESCRIPTION = "Falta el plano de emplazamiento firmado (sample)"
TASKS = ["Aportar plano de emplazamiento (sample)", "Revisar memoria (sample)"]
CONDITIONS = [
    "Ejecutar con paneles de fibrocemento (sample)",
    "Presentar plan de residuos (sample)",
]
PROJECT = MunicipalProject(id="project-1", code=CODE, study_id="study-1", current_phase=4)
ISSUED = IssuedDeliverableRef(id="deliverable-1", version=2, phase=4)
EDITOR = frozenset({ProjectRole.PROJECT_DIRECTOR})
EXPECT_DATA = {"expected_resumption": EXPECTED.isoformat()}
REQUIREMENT_DATA = {
    "description": DESCRIPTION,
    "received_on": RECEIVED.isoformat(),
    "due_on": DUE.isoformat(),
    "tasks": TASKS,
}
GRANT_DATA = {"conditions": CONDITIONS}


def a_context(role=Role.PROJECT_DIRECTOR, user_id="demo-user"):
    return RequestContext(study_id="study-1", user_id=user_id, role=role)


def a_procedure(status=MunicipalStatus.PRESENTED, version=1, requirements=(), **changes):
    procedure = MunicipalProcedure(
        id="procedure-1",
        project_id="project-1",
        status=status,
        presented_on=date(2026, 12, 1),
        granted_on=None,
        license_conditions=(),
        requirements=tuple(requirements),
        version=version,
    )
    return replace(procedure, **changes)


def a_requirement(status=RequirementStatus.OPEN, done=False, **changes):
    requirement = Requirement(
        id="requirement-1",
        description=DESCRIPTION,
        received_on=RECEIVED,
        due_on=DUE,
        status=status,
        completed_on=TODAY if status is RequirementStatus.CORRECTED else None,
        issued_deliverable_id="deliverable-1",
        issued_version=2,
        correction_deliverable_id="deliverable-1",
        correction_version=3,
        tasks=tuple(
            RequirementTask(id=f"task-{index}", description=text, done=done)
            for index, text in enumerate(TASKS, start=1)
        ),
    )
    return replace(requirement, **changes)


def a_pause(reason=PauseReason.AUTHORITY_WAIT, **changes):
    pause = Pause(
        id="pause-1",
        project_id="project-1",
        phase=4,
        reason=reason,
        started_on=date(2026, 12, 1),
        expected_resumption=EXPECTED,
        opened_by="demo-user",
    )
    return replace(pause, **changes)

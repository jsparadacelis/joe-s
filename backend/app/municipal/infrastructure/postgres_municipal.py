"""Postgres adapter of the municipal procedure (RGB-37).

Uses the business transaction's connection, so row-level security applies. Correcting an
issued deliverable reuses the documentary domain transition (`ISSUED -> CORRECTED`) and writes
only the live row: the issued copy in `deliverable_versions` stays immutable.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import replace
from datetime import datetime
from typing import Any

import psycopg

from backend.app.deliverables.domain.deliverable import Deliverable, DocumentStatus
from backend.app.deliverables.domain.status import Transition as DocumentTransition
from backend.app.municipal.domain.errors import (
    IssuedDeliverableMissing,
    ProcedureNotFound,
    ProjectNotFound,
)
from backend.app.municipal.domain.ports import IssuedDeliverableRef, MunicipalProject
from backend.app.municipal.domain.procedure import (
    MunicipalProcedure,
    MunicipalStatus,
    Requirement,
    RequirementStatus,
    RequirementTask,
)

_PROCEDURE_COLUMNS = (
    "id::text, project_id::text, status, presented_on, granted_on, license_conditions, version"
)
_REQUIREMENT_COLUMNS = (
    "id::text, description, received_on, due_on, status, completed_on, "
    "issued_deliverable_id::text, issued_version, correction_deliverable_id::text, "
    "correction_version, version"
)
_DELIVERABLE_COLUMNS = (
    "id::text, project_id::text, name, phase, status, version, author, reviewer, approver, "
    "signatory, issued_at, folder_link"
)


def _is_uuid(value: str) -> bool:
    try:
        uuid.UUID(value)
    except (AttributeError, TypeError, ValueError):
        return False
    return True


def _procedure(row: tuple[Any, ...], requirements: tuple[Requirement, ...]) -> MunicipalProcedure:
    return MunicipalProcedure(
        id=row[0],
        project_id=row[1],
        status=MunicipalStatus(row[2]),
        presented_on=row[3],
        granted_on=row[4],
        license_conditions=tuple(row[5] or ()),
        requirements=requirements,
        version=row[6],
    )


def _requirement(row: tuple[Any, ...], tasks: tuple[RequirementTask, ...]) -> Requirement:
    return Requirement(
        id=row[0],
        description=row[1],
        received_on=row[2],
        due_on=row[3],
        status=RequirementStatus(row[4]),
        completed_on=row[5],
        issued_deliverable_id=row[6],
        issued_version=row[7],
        correction_deliverable_id=row[8],
        correction_version=row[9],
        tasks=tasks,
        version=row[10],
    )


def _deliverable(row: tuple[Any, ...]) -> Deliverable:
    return Deliverable(
        id=row[0],
        project_id=row[1],
        name=row[2],
        phase=row[3],
        status=DocumentStatus(row[4]),
        version=row[5],
        author=row[6],
        reviewer=row[7],
        approver=row[8],
        signatory=row[9],
        issued_at=row[10],
        folder_link=row[11],
    )


class PostgresMunicipal:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def get_project(self, code: str, *, lock: bool = False) -> MunicipalProject | None:
        row = self._conn.execute(
            "SELECT id::text, code, study_id::text, current_phase FROM projects "
            "WHERE code = %s" + (" FOR UPDATE" if lock else ""),
            (code,),
        ).fetchone()
        return None if row is None else MunicipalProject(*row)

    def get(self, project_id: str, *, lock: bool = False) -> MunicipalProcedure | None:
        row = self._conn.execute(
            f"SELECT {_PROCEDURE_COLUMNS} FROM municipal_procedures "
            "WHERE project_id = %s::uuid" + (" FOR UPDATE" if lock else ""),
            (project_id,),
        ).fetchone()
        if row is None:
            return None
        requirement_rows = self._conn.execute(
            f"SELECT {_REQUIREMENT_COLUMNS} FROM municipal_requirements "
            "WHERE procedure_id = %s::uuid ORDER BY position, created_at, id",
            (row[0],),
        ).fetchall()
        task_rows = self._conn.execute(
            "SELECT requirement_id::text, id::text, description, done "
            "FROM municipal_requirement_tasks WHERE requirement_id IN "
            "(SELECT id FROM municipal_requirements WHERE procedure_id = %s::uuid) "
            "ORDER BY requirement_id, position, created_at, id",
            (row[0],),
        ).fetchall()
        tasks: dict[str, list[RequirementTask]] = {}
        for requirement_id, task_id, description, done in task_rows:
            tasks.setdefault(requirement_id, []).append(
                RequirementTask(id=task_id, description=description, done=done)
            )
        requirements = tuple(
            _requirement(requirement_row, tuple(tasks.get(requirement_row[0], ())))
            for requirement_row in requirement_rows
        )
        return _procedure(row, requirements)

    def add(self, project_id: str, procedure: MunicipalProcedure) -> MunicipalProcedure:
        row = self._conn.execute(
            "INSERT INTO municipal_procedures (study_id, project_id, status, presented_on, "
            "granted_on, license_conditions, version) "
            "SELECT study_id, id, %s, %s, %s, %s::jsonb, %s FROM projects "
            "WHERE id = %s::uuid RETURNING id::text, project_id::text",
            (
                procedure.status.value,
                procedure.presented_on,
                procedure.granted_on,
                json.dumps(list(procedure.license_conditions)),
                procedure.version,
                project_id,
            ),
        ).fetchone()
        if row is None:
            raise ProjectNotFound(project_id)
        return replace(procedure, id=row[0], project_id=row[1])

    def save(self, procedure: MunicipalProcedure) -> None:
        self._conn.execute(
            "UPDATE municipal_procedures SET status = %s, granted_on = %s, "
            "license_conditions = %s::jsonb, version = %s, updated_at = now() "
            "WHERE id = %s::uuid",
            (
                procedure.status.value,
                procedure.granted_on,
                json.dumps(list(procedure.license_conditions)),
                procedure.version,
                procedure.id,
            ),
        )

    def add_requirement(self, procedure_id: str, requirement: Requirement) -> Requirement:
        row = self._conn.execute(
            "INSERT INTO municipal_requirements (study_id, project_id, procedure_id, position, "
            "description, received_on, due_on, status, completed_on, issued_deliverable_id, "
            "issued_version, correction_deliverable_id, correction_version, version) "
            "SELECT study_id, project_id, id, "
            "(SELECT coalesce(max(position), 0) + 1 FROM municipal_requirements "
            "WHERE procedure_id = %s::uuid), "
            "%s, %s, %s, %s, %s, %s::uuid, %s, %s::uuid, %s, %s "
            "FROM municipal_procedures WHERE id = %s::uuid RETURNING id::text",
            (
                procedure_id,
                requirement.description,
                requirement.received_on,
                requirement.due_on,
                requirement.status.value,
                requirement.completed_on,
                requirement.issued_deliverable_id,
                requirement.issued_version,
                requirement.correction_deliverable_id,
                requirement.correction_version,
                requirement.version,
                procedure_id,
            ),
        ).fetchone()
        if row is None:
            raise ProcedureNotFound()
        requirement_id = row[0]
        tasks: list[RequirementTask] = []
        for position, task in enumerate(requirement.tasks, start=1):
            task_row = self._conn.execute(
                "INSERT INTO municipal_requirement_tasks (study_id, requirement_id, position, "
                "description, done) "
                "SELECT study_id, id, %s, %s, %s FROM municipal_requirements "
                "WHERE id = %s::uuid RETURNING id::text",
                (position, task.description, task.done, requirement_id),
            ).fetchone()
            if task_row is None:
                raise ProcedureNotFound()
            tasks.append(replace(task, id=task_row[0]))
        return replace(requirement, id=requirement_id, tasks=tuple(tasks))

    def save_requirement(self, requirement: Requirement) -> None:
        self._conn.execute(
            "UPDATE municipal_requirements SET status = %s, completed_on = %s, version = %s, "
            "updated_at = now() WHERE id = %s::uuid",
            (
                requirement.status.value,
                requirement.completed_on,
                requirement.version,
                requirement.id,
            ),
        )

    def save_task(self, requirement_id: str, task: RequirementTask) -> None:
        self._conn.execute(
            "UPDATE municipal_requirement_tasks SET done = %s "
            "WHERE id = %s::uuid AND requirement_id = %s::uuid",
            (task.done, task.id, requirement_id),
        )

    def get_issued_deliverable(
        self, project_id: str, deliverable_id: str | None = None
    ) -> IssuedDeliverableRef | None:
        if deliverable_id is not None:
            if not _is_uuid(deliverable_id):
                return None
            row = self._conn.execute(
                "SELECT id::text, version, phase FROM deliverables "
                "WHERE project_id = %s::uuid AND id = %s::uuid AND status = 'issued'",
                (project_id, deliverable_id),
            ).fetchone()
        else:
            row = self._conn.execute(
                "SELECT id::text, version, phase FROM deliverables "
                "WHERE project_id = %s::uuid AND status = 'issued' "
                "ORDER BY issued_at DESC NULLS LAST, created_at DESC, id DESC LIMIT 1",
                (project_id,),
            ).fetchone()
        return (
            None if row is None else IssuedDeliverableRef(id=row[0], version=row[1], phase=row[2])
        )

    def open_correction(
        self, project_id: str, deliverable_id: str, actor: str, at: datetime
    ) -> int:
        if not _is_uuid(deliverable_id):
            raise IssuedDeliverableMissing(deliverable_id)
        row = self._conn.execute(
            f"SELECT {_DELIVERABLE_COLUMNS} FROM deliverables "
            "WHERE project_id = %s::uuid AND id = %s::uuid FOR UPDATE",
            (project_id, deliverable_id),
        ).fetchone()
        if row is None:
            raise IssuedDeliverableMissing(deliverable_id)
        deliverable = _deliverable(row)
        if deliverable.status is not DocumentStatus.ISSUED:
            raise IssuedDeliverableMissing(deliverable_id)
        corrected = deliverable.transition(DocumentTransition.CORRECT, actor=actor, at=at)
        self._conn.execute(
            "UPDATE deliverables SET status = %s, version = %s, reviewer = %s, approver = %s, "
            "signatory = %s, issued_at = %s, updated_at = now() "
            "WHERE id = %s::uuid AND project_id = %s::uuid",
            (
                corrected.status.value,
                corrected.version,
                corrected.reviewer,
                corrected.approver,
                corrected.signatory,
                corrected.issued_at,
                corrected.id,
                corrected.project_id,
            ),
        )
        return corrected.version

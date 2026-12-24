"""Postgres adapter of the tasks context (RGB-40): uses the business transaction's connection,
so RLS applies. Ids coming from the URL or the body are checked before reaching a uuid column.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import psycopg

from backend.app.tasks.domain.commitment import Commitment
from backend.app.tasks.domain.errors import ProjectNotFound
from backend.app.tasks.domain.ports import TaskProject
from backend.app.tasks.domain.task import Task, TaskStatus
from backend.app.tasks.infrastructure.ids import is_uuid

_TASK_COLUMNS = (
    "id::text, project_id::text, phase, title, assignee_id::text, status, "
    "discard_reason, completed_on, created_by, version"
)
_COMMITMENT_COLUMNS = (
    "id::text, project_id::text, task_id::text, week_start, committed_by, "
    "committed_at, withdrawn_at, miss_cause, cause_recorded_by, cause_recorded_at, version"
)


def _task(row: tuple[Any, ...]) -> Task:
    return Task(
        id=row[0],
        project_id=row[1],
        phase=row[2],
        title=row[3],
        assignee_id=row[4],
        status=TaskStatus(row[5]),
        discard_reason=row[6],
        completed_on=row[7],
        created_by=row[8],
        version=row[9],
    )


def _commitment(row: tuple[Any, ...]) -> Commitment:
    return Commitment(
        id=row[0],
        project_id=row[1],
        task_id=row[2],
        week_start=row[3],
        committed_by=row[4],
        committed_at=row[5],
        withdrawn_at=row[6],
        miss_cause=row[7],
        cause_recorded_by=row[8],
        cause_recorded_at=row[9],
        version=row[10],
    )


class PostgresTasks:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def get_project(self, code: str, *, lock: bool = False) -> TaskProject | None:
        row = self._conn.execute(
            "SELECT id::text, code, current_phase, wip_limit FROM projects WHERE code = %s"
            + (" FOR UPDATE" if lock else ""),
            (code,),
        ).fetchone()
        return None if row is None else TaskProject(*row)

    def set_wip_limit(self, project_id: str, limit: int) -> None:
        if not is_uuid(project_id):
            return
        self._conn.execute(
            "UPDATE projects SET wip_limit = %s, updated_at = now() WHERE id = %s::uuid",
            (limit, project_id),
        )

    def list_tasks(self, project_id: str) -> list[Task]:
        if not is_uuid(project_id):
            return []
        found = self._conn.execute(
            f"SELECT {_TASK_COLUMNS} FROM project_tasks WHERE project_id = %s::uuid "
            "ORDER BY created_at, id",
            (project_id,),
        ).fetchall()
        return [_task(row) for row in found]

    def get_task(self, project_id: str, task_id: str, *, lock: bool = False) -> Task | None:
        if not is_uuid(project_id) or not is_uuid(task_id):
            return None
        row = self._conn.execute(
            f"SELECT {_TASK_COLUMNS} FROM project_tasks "
            "WHERE project_id = %s::uuid AND id = %s::uuid" + (" FOR UPDATE" if lock else ""),
            (project_id, task_id),
        ).fetchone()
        return None if row is None else _task(row)

    def add_task(self, project_id: str, task: Task) -> Task:
        row = self._conn.execute(
            "INSERT INTO project_tasks (study_id, project_id, phase, title, assignee_id, "
            "status, discard_reason, completed_on, created_by, version) "
            "SELECT study_id, id, %s, %s, %s::uuid, %s, %s, %s, %s, %s "
            "FROM projects WHERE id = %s::uuid RETURNING id::text",
            (
                task.phase,
                task.title,
                task.assignee_id,
                task.status.value,
                task.discard_reason,
                task.completed_on,
                task.created_by,
                task.version,
                project_id,
            ),
        ).fetchone()
        if row is None:
            raise ProjectNotFound(project_id)
        return replace(task, id=row[0], project_id=project_id)

    def save_task(self, task: Task) -> None:
        self._conn.execute(
            "UPDATE project_tasks SET title = %s, assignee_id = %s::uuid, status = %s, "
            "discard_reason = %s, completed_on = %s, version = %s, updated_at = now() "
            "WHERE id = %s::uuid",
            (
                task.title,
                task.assignee_id,
                task.status.value,
                task.discard_reason,
                task.completed_on,
                task.version,
                task.id,
            ),
        )

    def is_member(self, member_id: str) -> bool:
        if not is_uuid(member_id):
            return False
        row = self._conn.execute(
            "SELECT 1 FROM study_members WHERE id = %s::uuid AND status <> 'revoked'",
            (member_id,),
        ).fetchone()
        return row is not None

    def list_commitments(self, project_id: str) -> list[Commitment]:
        if not is_uuid(project_id):
            return []
        found = self._conn.execute(
            f"SELECT {_COMMITMENT_COLUMNS} FROM task_commitments "
            "WHERE project_id = %s::uuid ORDER BY created_at, id",
            (project_id,),
        ).fetchall()
        return [_commitment(row) for row in found]

    def get_commitment(
        self,
        project_id: str,
        task_id: str,
        week_start: Any,
        *,
        lock: bool = False,
    ) -> Commitment | None:
        if not is_uuid(project_id) or not is_uuid(task_id):
            return None
        row = self._conn.execute(
            f"SELECT {_COMMITMENT_COLUMNS} FROM task_commitments "
            "WHERE project_id = %s::uuid AND task_id = %s::uuid AND week_start = %s"
            + (" FOR UPDATE" if lock else ""),
            (project_id, task_id, week_start),
        ).fetchone()
        return None if row is None else _commitment(row)

    def add_commitment(self, project_id: str, commitment: Commitment) -> Commitment:
        row = self._conn.execute(
            "INSERT INTO task_commitments (study_id, project_id, task_id, week_start, "
            "committed_by, committed_at, withdrawn_at, miss_cause, cause_recorded_by, "
            "cause_recorded_at, version) "
            "SELECT study_id, id, %s::uuid, %s, %s, %s, %s, %s, %s, %s, %s "
            "FROM projects WHERE id = %s::uuid RETURNING id::text",
            (
                commitment.task_id,
                commitment.week_start,
                commitment.committed_by,
                commitment.committed_at,
                commitment.withdrawn_at,
                commitment.miss_cause,
                commitment.cause_recorded_by,
                commitment.cause_recorded_at,
                commitment.version,
                project_id,
            ),
        ).fetchone()
        if row is None:
            raise ProjectNotFound(project_id)
        return replace(commitment, id=row[0], project_id=project_id)

    def save_commitment(self, commitment: Commitment) -> None:
        self._conn.execute(
            "UPDATE task_commitments SET committed_by = %s, committed_at = %s, "
            "withdrawn_at = %s, miss_cause = %s, cause_recorded_by = %s, "
            "cause_recorded_at = %s, version = %s, updated_at = now() WHERE id = %s::uuid",
            (
                commitment.committed_by,
                commitment.committed_at,
                commitment.withdrawn_at,
                commitment.miss_cause,
                commitment.cause_recorded_by,
                commitment.cause_recorded_at,
                commitment.version,
                commitment.id,
            ),
        )

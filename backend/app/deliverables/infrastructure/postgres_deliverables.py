"""Postgres adapter of the deliverables: uses the business transaction's connection, so RLS
applies. The live document lives in `deliverables`; the immutable issued copies in
`deliverable_versions`.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import psycopg

from backend.app.deliverables.domain.deliverable import Deliverable, DocumentStatus
from backend.app.deliverables.domain.errors import ProjectNotFound
from backend.app.deliverables.domain.ports import DeliverableProject

_COLUMNS = (
    "id::text, project_id::text, name, phase, status, version, author, reviewer, approver, "
    "signatory, issued_at, folder_link"
)
_VERSION_COLUMNS = (
    "deliverable_id::text, project_id::text, name, phase, status, version, author, reviewer, "
    "approver, signatory, issued_at, folder_link"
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


class PostgresDeliverables:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def get_project(self, code: str, *, lock: bool = False) -> DeliverableProject | None:
        row = self._conn.execute(
            "SELECT id::text, code, current_phase FROM projects WHERE code = %s"
            + (" FOR UPDATE" if lock else ""),
            (code,),
        ).fetchone()
        return None if row is None else DeliverableProject(*row)

    def list(self, project_id: str) -> list[Deliverable]:
        rows = self._conn.execute(
            f"SELECT {_COLUMNS} FROM deliverables WHERE project_id = %s::uuid "
            "ORDER BY created_at, id",
            (project_id,),
        ).fetchall()
        return [_deliverable(row) for row in rows]

    def get(
        self, project_id: str, deliverable_id: str, *, lock: bool = False
    ) -> Deliverable | None:
        row = self._conn.execute(
            f"SELECT {_COLUMNS} FROM deliverables "
            "WHERE project_id = %s::uuid AND id = %s::uuid" + (" FOR UPDATE" if lock else ""),
            (project_id, deliverable_id),
        ).fetchone()
        return None if row is None else _deliverable(row)

    def add(self, project_id: str, deliverable: Deliverable) -> Deliverable:
        row = self._conn.execute(
            "INSERT INTO deliverables (study_id, project_id, name, phase, status, version, "
            "author, reviewer, approver, signatory, issued_at, folder_link) "
            "SELECT study_id, id, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s FROM projects "
            "WHERE id = %s::uuid RETURNING id::text",
            (
                deliverable.name,
                deliverable.phase,
                deliverable.status.value,
                deliverable.version,
                deliverable.author,
                deliverable.reviewer,
                deliverable.approver,
                deliverable.signatory,
                deliverable.issued_at,
                deliverable.folder_link,
                project_id,
            ),
        ).fetchone()
        if row is None:
            raise ProjectNotFound(project_id)
        return replace(deliverable, id=row[0], project_id=project_id)

    def save(self, deliverable: Deliverable) -> None:
        self._conn.execute(
            "UPDATE deliverables SET name = %s, phase = %s, status = %s, version = %s, "
            "reviewer = %s, approver = %s, signatory = %s, issued_at = %s, folder_link = %s, "
            "updated_at = now() WHERE id = %s::uuid",
            (
                deliverable.name,
                deliverable.phase,
                deliverable.status.value,
                deliverable.version,
                deliverable.reviewer,
                deliverable.approver,
                deliverable.signatory,
                deliverable.issued_at,
                deliverable.folder_link,
                deliverable.id,
            ),
        )

    def save_version(self, deliverable: Deliverable) -> None:
        self._conn.execute(
            "INSERT INTO deliverable_versions (study_id, deliverable_id, project_id, version, "
            "name, phase, status, author, reviewer, approver, signatory, issued_at, "
            "folder_link, frozen_by) "
            "SELECT study_id, %s::uuid, id, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s "
            "FROM projects WHERE id = %s::uuid",
            (
                deliverable.id,
                deliverable.version,
                deliverable.name,
                deliverable.phase,
                deliverable.status.value,
                deliverable.author,
                deliverable.reviewer,
                deliverable.approver,
                deliverable.signatory,
                deliverable.issued_at,
                deliverable.folder_link,
                deliverable.signatory or deliverable.author,
                deliverable.project_id,
            ),
        )

    def versions(self, deliverable_id: str) -> list[Deliverable]:
        rows = self._conn.execute(
            f"SELECT {_VERSION_COLUMNS} FROM deliverable_versions "
            "WHERE deliverable_id = %s::uuid ORDER BY version",
            (deliverable_id,),
        ).fetchall()
        return [_deliverable(row) for row in rows]

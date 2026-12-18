"""Postgres adapters of the change log (RGB-38): they use the business transaction's connection,
so RLS applies. The impact is stored as one flag and one description column per area.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb

from backend.app.changes.domain.change_request import (
    IMPACT_AREAS,
    ChangeRequest,
    Impact,
    ImpactArea,
)
from backend.app.changes.domain.errors import ProjectNotFound
from backend.app.changes.domain.ports import ChangeProject
from backend.app.changes.domain.status import ChangeStatus, DecisionMedium

_IMPACT_COLUMNS = tuple(
    column for area in IMPACT_AREAS for column in (f"impact_{area}", f"impact_{area}_description")
)
# Every column written by `add` and `save`, in the order of `_values`.
_WRITTEN = (
    "origin",
    "cause",
    "description",
    *_IMPACT_COLUMNS,
    "options",
    "recommendation",
    "decision",
    "affected_documents",
    "status",
    "version",
    "decision_date",
    "decision_medium",
    "decided_by",
)
_COLUMNS = "id::text, project_id::text, " + ", ".join(_WRITTEN)


def _is_uuid(text: str) -> bool:
    try:
        UUID(text)
    except (TypeError, ValueError):
        return False
    return True


def _values(change: ChangeRequest) -> tuple[Any, ...]:
    impact = tuple(
        value
        for area in IMPACT_AREAS
        for value in (
            getattr(change.impact, area).applies,
            getattr(change.impact, area).description,
        )
    )
    return (
        change.origin,
        change.cause,
        change.description,
        *impact,
        Jsonb(list(change.options)),
        change.recommendation,
        change.decision,
        Jsonb(list(change.affected_documents)),
        change.status.value,
        change.version,
        change.decision_date,
        None if change.decision_medium is None else change.decision_medium.value,
        change.decided_by,
    )


def _change(row: tuple[Any, ...]) -> ChangeRequest:
    values = dict(zip(("id", "project_id", *_WRITTEN), row, strict=True))
    impact = Impact(
        **{
            area: ImpactArea(values[f"impact_{area}"], values[f"impact_{area}_description"])
            for area in IMPACT_AREAS
        }
    )
    medium = values["decision_medium"]
    return ChangeRequest(
        id=values["id"],
        project_id=values["project_id"],
        origin=values["origin"],
        cause=values["cause"],
        description=values["description"],
        impact=impact,
        options=tuple(values["options"]),
        recommendation=values["recommendation"],
        decision=values["decision"],
        affected_documents=tuple(values["affected_documents"]),
        status=ChangeStatus(values["status"]),
        version=values["version"],
        decision_date=values["decision_date"],
        decision_medium=None if medium is None else DecisionMedium(medium),
        decided_by=values["decided_by"],
    )


class PostgresChangeRequests:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def get_project(self, code: str, *, lock: bool = False) -> ChangeProject | None:
        row = self._conn.execute(
            "SELECT id::text, code, current_phase FROM projects WHERE code = %s"
            + (" FOR UPDATE" if lock else ""),
            (code,),
        ).fetchone()
        return None if row is None else ChangeProject(*row)

    def list(self, project_id: str) -> list[ChangeRequest]:
        rows = self._conn.execute(
            f"SELECT {_COLUMNS} FROM change_requests WHERE project_id = %s::uuid "
            "ORDER BY created_at, id",
            (project_id,),
        ).fetchall()
        return [_change(row) for row in rows]

    def get(
        self, project_id: str, change_request_id: str, *, lock: bool = False
    ) -> ChangeRequest | None:
        # An id that is not a UUID names no change: answer "not found", not a database error.
        if not _is_uuid(change_request_id):
            return None
        row = self._conn.execute(
            f"SELECT {_COLUMNS} FROM change_requests "
            "WHERE project_id = %s::uuid AND id = %s::uuid" + (" FOR UPDATE" if lock else ""),
            (project_id, change_request_id),
        ).fetchone()
        return None if row is None else _change(row)

    def add(self, project_id: str, change: ChangeRequest) -> ChangeRequest:
        placeholders = ", ".join("%s" for _ in _WRITTEN)
        row = self._conn.execute(
            f"INSERT INTO change_requests (study_id, project_id, {', '.join(_WRITTEN)}) "
            f"SELECT study_id, id, {placeholders} FROM projects WHERE id = %s::uuid "
            "RETURNING id::text",
            (*_values(change), project_id),
        ).fetchone()
        if row is None:
            raise ProjectNotFound(project_id)
        return replace(change, id=row[0], project_id=project_id)

    def save(self, change: ChangeRequest) -> None:
        assignments = ", ".join(f"{column} = %s" for column in _WRITTEN)
        self._conn.execute(
            f"UPDATE change_requests SET {assignments}, updated_at = now() WHERE id = %s::uuid",
            (*_values(change), change.id),
        )


class PostgresDeliverableDirectory:
    """Reads the RGB-36 deliverables of a project, so a change can name them."""

    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def deliverable_ids(self, project_id: str) -> frozenset[str]:
        rows = self._conn.execute(
            "SELECT id::text FROM deliverables WHERE project_id = %s::uuid",
            (project_id,),
        ).fetchall()
        return frozenset(row[0] for row in rows)

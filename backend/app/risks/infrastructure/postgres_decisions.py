"""Postgres adapter of the approved decisions (RGB-39): uses the business transaction's
connection, so RLS applies. The table is insert-only; `superseded_by` is read back from the
decision whose `supersedes` points at this one.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import psycopg

from backend.app.risks.domain.decision import DecisionRecord
from backend.app.risks.domain.errors import ProjectNotFound
from backend.app.risks.domain.ports import RiskProject
from backend.app.risks.infrastructure.ids import is_uuid

_SELECT = (
    "SELECT d.id::text, d.project_id::text, d.summary, d.decided_by, d.decided_on, "
    "d.recorded_by, d.supersedes::text, s.id::text "
    "FROM decisions d LEFT JOIN decisions s ON s.supersedes = d.id "
)


def _decision(row: tuple[Any, ...]) -> DecisionRecord:
    return DecisionRecord(*row)


class PostgresDecisions:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def get_project(self, code: str, *, lock: bool = False) -> RiskProject | None:
        row = self._conn.execute(
            "SELECT id::text, code, current_phase FROM projects WHERE code = %s"
            + (" FOR UPDATE" if lock else ""),
            (code,),
        ).fetchone()
        return None if row is None else RiskProject(*row)

    def list(self, project_id: str) -> list[DecisionRecord]:
        rows = self._conn.execute(
            _SELECT + "WHERE d.project_id = %s::uuid ORDER BY d.decided_on, d.created_at, d.id",
            (project_id,),
        ).fetchall()
        return [_decision(row) for row in rows]

    def get(
        self, project_id: str, decision_id: str, *, lock: bool = False
    ) -> DecisionRecord | None:
        """`lock` takes no row lock: the API may not UPDATE decisions, which `FOR UPDATE`
        requires. Writers are serialized by the project lock (`get_project(lock=True)`) and
        the database keeps `supersedes` unique anyway."""
        if not is_uuid(decision_id):
            return None
        row = self._conn.execute(
            _SELECT + "WHERE d.project_id = %s::uuid AND d.id = %s::uuid",
            (project_id, decision_id),
        ).fetchone()
        return None if row is None else _decision(row)

    def add(self, project_id: str, decision: DecisionRecord) -> DecisionRecord:
        row = self._conn.execute(
            "INSERT INTO decisions (study_id, project_id, summary, decided_by, decided_on, "
            "recorded_by, supersedes) "
            "SELECT study_id, id, %s, %s, %s, %s, %s::uuid FROM projects "
            "WHERE id = %s::uuid RETURNING id::text",
            (
                decision.summary,
                decision.decided_by,
                decision.decided_on,
                decision.recorded_by,
                decision.supersedes,
                project_id,
            ),
        ).fetchone()
        if row is None:
            raise ProjectNotFound(project_id)
        return replace(decision, id=row[0], project_id=project_id)

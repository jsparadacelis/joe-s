"""Postgres adapter of the risks and issues (RGB-39): uses the business transaction's
connection, so RLS applies. `issue_id` is not stored: it is read back from the issue whose
`from_risk_id` points at the risk.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import psycopg

from backend.app.risks.domain.errors import ProjectNotFound
from backend.app.risks.domain.ports import RiskProject
from backend.app.risks.domain.risk import Impact, Risk, RiskKind, RiskStatus
from backend.app.risks.infrastructure.ids import is_uuid

_SELECT = (
    "SELECT r.id::text, r.project_id::text, r.kind, r.status, r.description, r.impact, "
    "r.owner_id::text, r.response, r.review_on, r.origin_alert, r.dismissal_reason, "
    "r.from_risk_id::text, i.id::text, r.version "
    "FROM risks r LEFT JOIN risks i ON i.from_risk_id = r.id "
)


def _risk(row: tuple[Any, ...]) -> Risk:
    return Risk(
        id=row[0],
        project_id=row[1],
        kind=RiskKind(row[2]),
        status=RiskStatus(row[3]),
        description=row[4],
        impact=Impact(row[5]),
        owner_id=row[6],
        response=row[7],
        review_on=row[8],
        origin_alert=row[9],
        dismissal_reason=row[10],
        from_risk_id=row[11],
        issue_id=row[12],
        version=row[13],
    )


class PostgresRisks:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def get_project(self, code: str, *, lock: bool = False) -> RiskProject | None:
        row = self._conn.execute(
            "SELECT id::text, code, current_phase FROM projects WHERE code = %s"
            + (" FOR UPDATE" if lock else ""),
            (code,),
        ).fetchone()
        return None if row is None else RiskProject(*row)

    def list(self, project_id: str) -> list[Risk]:
        rows = self._conn.execute(
            _SELECT + "WHERE r.project_id = %s::uuid ORDER BY r.created_at, r.id",
            (project_id,),
        ).fetchall()
        return [_risk(row) for row in rows]

    def get(self, project_id: str, risk_id: str, *, lock: bool = False) -> Risk | None:
        if not is_uuid(risk_id):
            return None
        row = self._conn.execute(
            _SELECT
            + "WHERE r.project_id = %s::uuid AND r.id = %s::uuid"
            + (" FOR UPDATE OF r" if lock else ""),
            (project_id, risk_id),
        ).fetchone()
        return None if row is None else _risk(row)

    def add(self, project_id: str, risk: Risk) -> Risk:
        row = self._conn.execute(
            "INSERT INTO risks (study_id, project_id, kind, status, description, impact, "
            "owner_id, response, review_on, origin_alert, dismissal_reason, from_risk_id, "
            "version) "
            "SELECT study_id, id, %s, %s, %s, %s, %s::uuid, %s, %s, %s, %s, %s::uuid, %s "
            "FROM projects WHERE id = %s::uuid RETURNING id::text",
            (
                risk.kind.value,
                risk.status.value,
                risk.description,
                risk.impact.value,
                risk.owner_id,
                risk.response,
                risk.review_on,
                risk.origin_alert,
                risk.dismissal_reason,
                risk.from_risk_id,
                risk.version,
                project_id,
            ),
        ).fetchone()
        if row is None:
            raise ProjectNotFound(project_id)
        return replace(risk, id=row[0], project_id=project_id)

    def save(self, risk: Risk) -> None:
        self._conn.execute(
            "UPDATE risks SET status = %s, description = %s, impact = %s, owner_id = %s::uuid, "
            "response = %s, review_on = %s, dismissal_reason = %s, version = %s, "
            "updated_at = now() WHERE id = %s::uuid",
            (
                risk.status.value,
                risk.description,
                risk.impact.value,
                risk.owner_id,
                risk.response,
                risk.review_on,
                risk.dismissal_reason,
                risk.version,
                risk.id,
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

    def has_pending_alert(self, project_id: str, alert_code: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM risks WHERE project_id = %s::uuid AND origin_alert = %s "
            "AND status IN ('proposed', 'open')",
            (project_id, alert_code),
        ).fetchone()
        return row is not None

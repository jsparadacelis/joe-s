"""Postgres adapter of the preliminary package: uses the business transaction's connection, so
RLS applies. The draft lives in `preliminary_packages`; the frozen copy in the phase 3 exit
deliverable and `frozen_versions`."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from backend.app.preliminary.domain.ports import PackageProject
from backend.app.preliminary.domain.preliminary_package import PRELIMINARY_PHASE


def _cost(value: Decimal | None) -> int | float | None:
    if value is None:
        return None
    return int(value) if value == value.to_integral_value() else float(value)


class PostgresPreliminaryPackages:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def get_project(self, code: str, *, lock: bool = False) -> PackageProject | None:
        row = self._conn.execute(
            "SELECT id::text, code, current_phase FROM projects WHERE code = %s"
            + (" FOR UPDATE" if lock else ""),
            (code,),
        ).fetchone()
        return None if row is None else PackageProject(*row)

    def get_package(self, project_id: str) -> dict[str, Any]:
        row = self._conn.execute(
            "SELECT alternatives, target_cost, materiality_links, client_approval_date::text, "
            "client_approval_registered_by FROM preliminary_packages "
            "WHERE project_id = %s::uuid",
            (project_id,),
        ).fetchone()
        if row is None:
            return {}
        alternatives, cost, links, approval_date, registered_by = row
        return {
            "alternatives": alternatives,
            "target_cost": _cost(cost),
            "materiality_links": links,
            "client_approval": None
            if approval_date is None
            else {"date": approval_date, "registered_by": registered_by},
        }

    def save_package(self, project_id: str, package: dict[str, Any]) -> None:
        approval = package.get("client_approval") or {}
        self._conn.execute(
            "INSERT INTO preliminary_packages (study_id, project_id, alternatives, target_cost, "
            "materiality_links, client_approval_date, client_approval_registered_by) "
            "SELECT study_id, id, %s, %s, %s, %s::date, %s FROM projects WHERE id = %s::uuid "
            "ON CONFLICT (project_id) DO UPDATE SET alternatives = EXCLUDED.alternatives, "
            "target_cost = EXCLUDED.target_cost, "
            "materiality_links = EXCLUDED.materiality_links, "
            "client_approval_date = EXCLUDED.client_approval_date, "
            "client_approval_registered_by = EXCLUDED.client_approval_registered_by, "
            "updated_at = now()",
            (
                Jsonb(package.get("alternatives") or []),
                package.get("target_cost"),
                Jsonb(package.get("materiality_links") or []),
                approval.get("date"),
                approval.get("registered_by"),
                project_id,
            ),
        )

    def finalize(self, project_id: str, content: dict[str, Any]) -> None:
        self._conn.execute(
            "INSERT INTO exit_deliverables (study_id, project_id, phase, content, complete, "
            "approved) SELECT study_id, id, %s, %s, true, true FROM projects "
            "WHERE id = %s::uuid "
            "ON CONFLICT (project_id, phase) DO UPDATE SET content = EXCLUDED.content, "
            "complete = true, approved = true, updated_at = now()",
            (PRELIMINARY_PHASE, Jsonb(content), project_id),
        )

    def get_frozen(self, project_id: str, phase: int) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT content FROM frozen_versions WHERE project_id = %s::uuid AND phase = %s "
            "ORDER BY version DESC LIMIT 1",
            (project_id, phase),
        ).fetchone()
        return None if row is None else row[0]

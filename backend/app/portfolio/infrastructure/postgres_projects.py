"""Postgres adapter for the portfolio reads: RLS limits every query to the study."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

import psycopg

from backend.app.portfolio.domain.project import ProjectRecord

# The partial unique index guarantees at most one open pause per project: no duplicated rows.
_SELECT = (
    "SELECT p.id::text, p.code, p.name, p.current_phase, p.paused, p.traffic_light, "
    "NULLIF(btrim(d.content->>'next_milestone'), ''), p.responsible_id, p.updated_at, "
    "o.reason, o.expected_resumption, op.project_type, d.updated_at, "
    "NULLIF(btrim(d.content->>'project_director'), ''), "
    "NULLIF(d.content->>'next_milestone_on', '')::date "
    "FROM projects p LEFT JOIN pauses o ON o.project_id = p.id AND o.resumed_on IS NULL "
    "LEFT JOIN exit_deliverables d ON d.project_id = p.id AND d.phase = 1 "
    "LEFT JOIN opportunities op ON op.project_id = p.id"
)


class PostgresProjects:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def list_projects(self) -> list[ProjectRecord]:
        rows = self._conn.execute(
            f"{_SELECT} WHERE p.current_phase BETWEEN 0 AND 6 "
            "AND NOT EXISTS (SELECT 1 FROM promotions dnp WHERE dnp.project_id = p.id "
            "AND dnp.action = 'do_not_pursue' AND dnp.outcome = 'ok') ORDER BY p.code"
        ).fetchall()
        records = [self._record(row) for row in rows]
        return self._with_timing(records)

    def find(self, code: str) -> ProjectRecord | None:
        row = self._conn.execute(f"{_SELECT} WHERE p.code = %s", (code,)).fetchone()
        return None if row is None else self._record(row)

    @staticmethod
    def _record(row: tuple) -> ProjectRecord:
        (
            project_id,
            code,
            name,
            current_phase,
            paused,
            traffic_light,
            next_milestone,
            responsible_id,
            updated_at,
            pause_reason,
            pause_expected_resumption,
            project_type,
            sheet_updated_at,
            owner_name,
            next_milestone_date,
        ) = row
        return ProjectRecord(
            code=code,
            name=name,
            current_phase=current_phase,
            paused=paused,
            traffic_light=traffic_light,
            next_milestone=next_milestone,
            responsible_id=responsible_id,
            updated_at=updated_at,
            pause_reason=pause_reason,
            pause_expected_resumption=pause_expected_resumption,
            project_type=project_type,
            sheet_updated_at=sheet_updated_at,
            next_milestone_date=next_milestone_date,
            owner_name=owner_name,
            project_id=project_id,
        )

    def _with_timing(self, records: list[ProjectRecord]) -> list[ProjectRecord]:
        if not records:
            return records
        project_ids = [record.project_id for record in records]
        # Every query stays on the caller's RLS-scoped connection; these are bulk reads, not N+1.
        plans = self._conn.execute(
            "SELECT project_id::text, weeks FROM project_plans WHERE project_id = ANY(%s::uuid[])",
            (project_ids,),
        ).fetchall()
        promotions = self._conn.execute(
            "SELECT project_id::text, to_phase, (created_at AT TIME ZONE 'UTC')::date "
            "FROM promotions WHERE project_id = ANY(%s::uuid[]) AND action = 'promote' "
            "AND outcome = 'ok' ORDER BY project_id, created_at",
            (project_ids,),
        ).fetchall()
        pauses = self._conn.execute(
            "SELECT project_id::text, started_on, resumed_on, reason FROM pauses "
            "WHERE project_id = ANY(%s::uuid[]) ORDER BY project_id, started_on",
            (project_ids,),
        ).fetchall()

        plan_by_id = {project_id: tuple(weeks) for project_id, weeks in plans}
        phases_by_id: dict[str, list[tuple[int, date]]] = {}
        for project_id, phase, entered_on in promotions:
            if phase is not None:
                phases_by_id.setdefault(project_id, []).append((phase, entered_on))
        pauses_by_id: dict[str, list[tuple[date, date | None, str]]] = {}
        for project_id, start, end, reason in pauses:
            pauses_by_id.setdefault(project_id, []).append((start, end, reason))

        return [
            replace(
                record,
                plan_weeks=plan_by_id.get(record.project_id),
                phase_entries=tuple(phases_by_id.get(record.project_id, ())),
                pause_spans=tuple(pauses_by_id.get(record.project_id, ())),
            )
            for record in records
        ]

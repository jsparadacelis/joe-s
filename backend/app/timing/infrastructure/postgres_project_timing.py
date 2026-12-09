"""Postgres reader of a project's timing: uses the request transaction (RLS limits it to the study).

The sources are those of the portfolio's clock (`phase_clock`): the confirmed plan, the last
successful promotion into each phase and the pauses. Built from the domain enums.
"""

from __future__ import annotations

import psycopg

from backend.app.lifecycle.domain.promotion import Action, PromotionOutcome
from backend.app.timing.domain.project_timing import TimingRecord
from backend.app.timing.infrastructure.postgres_pauses import PAUSE_COLUMNS, pause_from_row


class PostgresProjectTiming:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def find(self, code: str) -> TimingRecord | None:
        row = self._conn.execute(
            "SELECT p.id::text, p.code, p.current_phase, pl.weeks FROM projects p "
            "LEFT JOIN project_plans pl ON pl.project_id = p.id WHERE p.code = %s",
            (code,),
        ).fetchone()
        if row is None:
            return None
        project_id, code, current_phase, weeks = row
        entries = self._conn.execute(
            "SELECT to_phase, max(created_at) FROM promotions WHERE project_id = %s::uuid "
            "AND action = %s AND outcome = %s GROUP BY to_phase ORDER BY to_phase",
            (project_id, Action.PROMOTE.value, PromotionOutcome.OK.value),
        ).fetchall()
        pauses = self._conn.execute(
            f"SELECT {PAUSE_COLUMNS} FROM pauses WHERE project_id = %s::uuid "
            "ORDER BY started_on DESC, created_at DESC, id",
            (project_id,),
        ).fetchall()
        return TimingRecord(
            code=code,
            current_phase=current_phase,
            plan_weeks=None if weeks is None else tuple(weeks),
            phase_entries=tuple((phase, at) for phase, at in entries),
            pauses=tuple(pause_from_row(p) for p in pauses),
        )

"""Postgres adapter for the portfolio reads: RLS limits every query to the study."""

from __future__ import annotations

from dataclasses import replace

import psycopg

from backend.app.lifecycle.domain.phases import LAST_PHASE
from backend.app.lifecycle.infrastructure.pursued import discard_reason, pursued_project
from backend.app.portfolio.domain.project import ProjectRecord
from backend.app.timing.infrastructure.phase_clock import (
    PHASE_CLOCK_COLUMNS,
    phase_clock_from_row,
    phase_clock_joins,
)

# The partial unique index guarantees at most one open pause per project: no duplicated rows.
# The last activity of each project is one aggregate over the study's audit log (RLS keeps it to
# the study), joined by code, so the whole portfolio is still one query.
_SELECT = (
    "SELECT p.code, p.name, p.current_phase, p.paused, p.next_milestone, "
    "p.responsible_id, p.updated_at, o.reason, o.expected_resumption, op.project_type, "
    f"a.last_audited_at, p.next_milestone_on, NOT ({pursued_project('p')}) AS discarded, "
    f"{discard_reason('p')}, {PHASE_CLOCK_COLUMNS} "
    "FROM projects p LEFT JOIN pauses o ON o.project_id = p.id AND o.resumed_on IS NULL "
    "LEFT JOIN opportunities op ON op.project_id = p.id "
    f"{phase_clock_joins('p')} "
    "LEFT JOIN (SELECT entity_id, max(created_at) AS last_audited_at FROM audit_events "
    "WHERE outcome = 'ok' GROUP BY entity_id) a ON a.entity_id = p.code"
)

_RECORD_COLUMNS = 14


def _record(row) -> ProjectRecord:
    """The first columns are the record; the rest are the clock's (`PHASE_CLOCK_COLUMNS`)."""
    record = ProjectRecord(
        *row[:_RECORD_COLUMNS], clock=phase_clock_from_row(row[2], row[_RECORD_COLUMNS:])
    )
    # The reason of a decision that is no longer in force (the project moved on) is not exposed.
    return record if record.discarded else replace(record, discard_reason=None)


class PostgresProjects:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def list_projects(self) -> list[ProjectRecord]:
        """Every open project the study still pursues (phases 0 to 6)."""
        rows = self._conn.execute(
            f"{_SELECT} WHERE {pursued_project('p')} AND p.current_phase < {LAST_PHASE} "
            "ORDER BY p.code"
        ).fetchall()
        return [_record(row) for row in rows]

    def find(self, code: str) -> ProjectRecord | None:
        """A project by code, discarded or not: its page can still be opened."""
        row = self._conn.execute(f"{_SELECT} WHERE p.code = %s", (code,)).fetchone()
        return None if row is None else _record(row)

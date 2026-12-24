"""Postgres adapters of the reports and the AI runs (RGB-42), on the transaction's connection:
RLS limits every query to the study."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from backend.app.weekly_report.domain.report import (
    AGENT,
    DRAFT,
    NewRun,
    ProjectText,
    RunResult,
    WeeklyReport,
)

_SELECT = (
    "SELECT w.week_start, w.status, w.version, w.content, w.run_id::text, w.generated_at, "
    "r.instructions_version, coalesce(r.model, r.requested_model) "
    "FROM weekly_reports w JOIN ai_runs r ON r.id = w.run_id "
)


class PostgresWeeklyReports:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def get(self, week_start: date, *, lock: bool = False) -> WeeklyReport | None:
        row = self._conn.execute(
            _SELECT + "WHERE w.week_start = %s" + (" FOR UPDATE OF w" if lock else ""),
            (week_start,),
        ).fetchone()
        return None if row is None else WeeklyReport(*row)

    def list(self) -> list[WeeklyReport]:
        rows = self._conn.execute(_SELECT + "ORDER BY w.week_start DESC").fetchall()
        return [WeeklyReport(*row) for row in rows]

    def save_draft(
        self, week_start: date, content: Mapping[str, Any], run_id: str, generated_at: datetime
    ) -> WeeklyReport | None:
        row = self._conn.execute(
            "INSERT INTO weekly_reports (study_id, week_start, content, run_id, generated_at) "
            "VALUES (app_study_id()::uuid, %s, %s, %s::uuid, %s) "
            "ON CONFLICT (study_id, week_start) DO UPDATE SET content = excluded.content, "
            "run_id = excluded.run_id, generated_at = excluded.generated_at, "
            "version = weekly_reports.version + 1, updated_at = now() "
            "WHERE weekly_reports.status = %s RETURNING id",
            (week_start, Jsonb(dict(content)), run_id, generated_at, DRAFT),
        ).fetchone()
        return None if row is None else self.get(week_start)

    def project_texts(self, codes: list[str]) -> dict[str, ProjectText]:
        rows = self._conn.execute(
            "SELECT code, name, next_milestone FROM projects WHERE code = ANY(%s)", (codes,)
        ).fetchall()
        return {code: ProjectText(name, milestone) for code, name, milestone in rows}


class PostgresAiRuns:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def interrupt_stale(self, week_start: date, started_before: datetime, now: datetime) -> int:
        return self._conn.execute(
            "UPDATE ai_runs SET outcome = 'failed', failure_reason = 'interrupted', "
            "finished_at = %s WHERE agent = %s AND week_start = %s AND outcome = 'running' "
            "AND started_at < %s",
            (now, AGENT, week_start, started_before),
        ).rowcount

    def start(self, run: NewRun) -> str | None:
        row = self._conn.execute(
            "INSERT INTO ai_runs (study_id, agent, week_start, instructions_version, "
            "requested_model, input, started_by, started_at) "
            "VALUES (app_study_id()::uuid, %s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (study_id, agent, week_start) WHERE outcome = 'running' DO NOTHING "
            "RETURNING id::text",
            (
                AGENT,
                run.week_start,
                run.instructions_version,
                run.requested_model,
                Jsonb(dict(run.input)),
                run.started_by,
                run.started_at,
            ),
        ).fetchone()
        return None if row is None else row[0]

    def finish(self, run_id: str, result: RunResult) -> bool:
        return (
            self._conn.execute(
                "UPDATE ai_runs SET outcome = %s, output = %s, model = %s, input_tokens = %s, "
                "output_tokens = %s, failure_reason = %s, failure_detail = %s, finished_at = %s "
                "WHERE id = %s::uuid AND outcome = 'running'",
                (
                    "ok" if result.failure_reason is None else "failed",
                    result.output,
                    result.model,
                    result.input_tokens,
                    result.output_tokens,
                    result.failure_reason,
                    result.failure_detail,
                    result.finished_at,
                    run_id,
                ),
            ).rowcount
            == 1
        )

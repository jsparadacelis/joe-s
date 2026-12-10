"""Lifecycle Postgres adapter: uses the business transaction's connection."""

from __future__ import annotations

import psycopg
from psycopg.types.json import Jsonb

from backend.app.lifecycle.domain.deliverable import ExitDeliverable
from backend.app.lifecycle.domain.frozen_version import FrozenVersion
from backend.app.lifecycle.domain.next_milestone import NextMilestone
from backend.app.lifecycle.domain.project import Project
from backend.app.lifecycle.domain.promotion import Action, Promotion, PromotionOutcome


class PostgresLifecycle:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def get_project(self, code: str, *, lock: bool = True) -> Project | None:
        row = self._conn.execute(
            "SELECT id::text, study_id::text, code, name, current_phase, active, paused, "
            "responsible_id, next_milestone, next_milestone_on FROM projects "
            "WHERE code = %s" + (" FOR UPDATE" if lock else ""),
            (code,),
        ).fetchone()
        if row is None:
            return None
        (
            id_,
            study_id,
            code,
            name,
            phase,
            active,
            paused,
            responsible,
            milestone,
            milestone_on,
        ) = row
        return Project(
            id=id_,
            study_id=study_id,
            code=code,
            name=name,
            current_phase=phase,
            active=active,
            paused=paused,
            responsible_id=responsible,
            next_milestone=milestone,
            next_milestone_on=milestone_on,
        )

    def get_deliverable(self, project_id: str, phase: int) -> ExitDeliverable | None:
        row = self._conn.execute(
            "SELECT content, complete, approved FROM exit_deliverables "
            "WHERE project_id = %s::uuid AND phase = %s",
            (project_id, phase),
        ).fetchone()
        return None if row is None else ExitDeliverable(phase, row[0], row[1], row[2])

    def next_version(self, project_id: str, phase: int) -> int:
        return self._conn.execute(
            "SELECT coalesce(max(version), 0) + 1 FROM frozen_versions "
            "WHERE project_id = %s::uuid AND phase = %s",
            (project_id, phase),
        ).fetchone()[0]

    def freeze(self, version: FrozenVersion) -> None:
        self._conn.execute(
            "INSERT INTO frozen_versions (study_id, project_id, phase, version, content, "
            "frozen_by) VALUES (%s::uuid, %s::uuid, %s, %s, %s, %s)",
            (
                version.study_id,
                version.project_id,
                version.phase,
                version.version,
                Jsonb(version.content),
                version.frozen_by,
            ),
        )

    def discarding_decision(self, project_id: str) -> Promotion | None:
        row = self._conn.execute(
            "SELECT study_id::text, project_id::text, action, from_phase, to_phase, user_id, "
            "reason, outcome, created_at FROM promotions "
            "WHERE project_id = %s::uuid AND action = %s AND outcome = %s "
            "ORDER BY created_at DESC LIMIT 1",
            (project_id, Action.DO_NOT_PURSUE.value, PromotionOutcome.OK.value),
        ).fetchone()
        if row is None:
            return None
        return Promotion(
            study_id=row[0],
            project_id=row[1],
            action=Action(row[2]),
            from_phase=row[3],
            to_phase=row[4],
            user_id=row[5],
            reason=row[6],
            outcome=PromotionOutcome(row[7]),
            recorded_at=row[8],
        )

    def record_promotion(self, promotion: Promotion) -> None:
        self._conn.execute(
            "INSERT INTO promotions (study_id, project_id, action, from_phase, to_phase, "
            "user_id, outcome, reason, created_at) VALUES (%s::uuid, %s::uuid, %s, %s, %s, %s, "
            "%s, %s, coalesce(%s::timestamptz, now()))",
            (
                promotion.study_id,
                promotion.project_id,
                promotion.action.value,
                promotion.from_phase,
                promotion.to_phase,
                promotion.user_id,
                promotion.outcome.value,
                promotion.reason,
                promotion.recorded_at,
            ),
        )

    def change_phase(self, project_id: str, phase: int) -> None:
        self._conn.execute(
            "UPDATE projects SET current_phase = %s, updated_at = now() WHERE id = %s::uuid",
            (phase, project_id),
        )

    def open_deliverable(self, project_id: str, phase: int) -> None:
        self._conn.execute(
            "INSERT INTO exit_deliverables (study_id, project_id, phase) "
            "SELECT study_id, id, %s FROM projects WHERE id = %s::uuid "
            "ON CONFLICT (project_id, phase) DO NOTHING",
            (phase, project_id),
        )

    def set_next_milestone(self, project_id: str, milestone: NextMilestone) -> None:
        self._conn.execute(
            "UPDATE projects SET next_milestone = %s, next_milestone_on = %s, updated_at = now() "
            "WHERE id = %s::uuid",
            (milestone.name, milestone.due_on, project_id),
        )

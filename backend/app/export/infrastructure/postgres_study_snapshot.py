"""Reads every exported entity of the study on the connection of one read-only snapshot.

Row-level security is the only filter: the connection runs as `rgb_app` with the study set, so
no query here names the study.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import psycopg
from psycopg import sql

from backend.app.export.domain.entities import EXPORTED_ENTITIES, ExportedEntity
from backend.app.export.domain.people import replace_subjects
from backend.app.export.domain.snapshot import EntityRows, StudySnapshot


@dataclass(frozen=True)
class _People:
    """How a person is named in the export: the member's email, found by the member id or by
    the Supabase Auth subject."""

    by_member_id: dict[str, str]
    by_subject: dict[str, str]

    def name(self, value: str) -> str:
        return self.by_subject.get(value) or self.by_member_id.get(value) or value


class PostgresStudySnapshot:
    def __init__(self, conn: psycopg.Connection, study_id: str) -> None:
        self._conn = conn
        self._study_id = study_id

    def read(self) -> StudySnapshot:
        people = self._people()
        entities = tuple(self._read_entity(entity, people) for entity in EXPORTED_ENTITIES)
        return StudySnapshot(self._study_id, entities)

    def _people(self) -> _People:
        rows = self._conn.execute("SELECT id::text, email, user_id FROM study_members").fetchall()
        return _People(
            by_member_id={member_id: email for member_id, email, _ in rows},
            by_subject={subject: email for _, email, subject in rows if subject},
        )

    def _read_entity(self, entity: ExportedEntity, people: _People) -> EntityRows:
        query = sql.SQL("SELECT * FROM {} ORDER BY {}").format(
            sql.Identifier(entity.name),
            sql.SQL(", ").join(sql.Identifier(column) for column in entity.order_by),
        )
        cursor = self._conn.execute(query)
        names = [column.name for column in cursor.description or ()]
        keep = [i for i, name in enumerate(names) if name not in entity.omitted_columns]
        person = {i for i, name in enumerate(names) if name in entity.person_columns}
        rows = tuple(
            tuple(_cell(row[i], i in person, people) for i in keep) for row in cursor.fetchall()
        )
        return EntityRows(entity.name, tuple(names[i] for i in keep), rows)


def _cell(value: Any, is_person: bool, people: _People) -> Any:
    if is_person and isinstance(value, str):
        return people.name(value)
    if isinstance(value, (dict, list)):
        # JSON (the audit log above all) quotes who did what: same rule as the columns.
        return replace_subjects(value, people.by_subject)
    return value

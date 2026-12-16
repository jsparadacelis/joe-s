"""The `ActiveAlerts` port over the cross-data alerts of RGB-31 (RGB-39).

Recalculated on every call from the saved technical data and the project sheet, with the same
rules as `GET /alerts`, inside the RLS of the business transaction. Read only. The risks
application never imports the technical data context: only this adapter does. The technical
data adapter itself is wired by the composition root alone, so the rows are read here.
"""

from __future__ import annotations

import psycopg

from backend.app.risks.domain.risk import AlertRef
from backend.app.technical_data.application.get_alerts import sheet_alerts
from backend.app.technical_data.domain.catalog import Source
from backend.app.technical_data.domain.datum import TechnicalDatum
from backend.app.technical_data.domain.technical_data import TechnicalData
from backend.app.technical_data.infrastructure.postgres_project_facts import (
    PostgresProjectFacts,
)


class TechnicalDataAlerts:
    def __init__(self, conn: psycopg.Connection) -> None:
        self._conn = conn

    def alerts_of(self, project_id: str) -> list[AlertRef]:
        rows = self._conn.execute(
            "SELECT field_id, value, source, original, verified FROM technical_data "
            "WHERE project_id = %s::uuid",
            (project_id,),
        ).fetchall()
        sheet = TechnicalData.from_rows(
            TechnicalDatum(
                field_id=field_id,
                value=value,
                source=Source(source),
                original=original,
                verified=verified,
            )
            for field_id, value, source, original, verified in rows
        )
        facts = PostgresProjectFacts(self._conn).facts_of(project_id)
        return [
            AlertRef(
                code=alert.code,
                severity=alert.severity.value,
                message=alert.message,
                suggestion=alert.suggestion,
            )
            for alert in sheet_alerts(sheet, facts)
        ]

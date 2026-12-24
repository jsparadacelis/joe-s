"""Export the whole study (RGB-44).

Only a partner or a director may do it. The data are read in one coherent snapshot, and the
export is audited afterwards with the number of rows of each entity, never with their content.
The audit goes in its own unit because a read-only snapshot cannot write; if it fails nothing is
delivered.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum

from backend.app.access.application.guard import require
from backend.app.access.domain.actions import Action
from backend.app.access.domain.errors import NotPermitted
from backend.app.audit.application.record import audit
from backend.app.audit.domain.event import Outcome
from backend.app.audit.domain.ports import AuditLog
from backend.app.export.domain.ports import StudySnapshotReader
from backend.app.export.domain.snapshot import StudySnapshot
from backend.app.shared.clock import STUDIO_TIMEZONE
from backend.app.study.domain.context import RequestContext

AUDIT_ENTITY = "study_export"


class ExportFormat(str, Enum):
    JSON = "json"
    ZIP = "zip"


@dataclass(frozen=True)
class StudyExport:
    snapshot: StudySnapshot
    exported_at: datetime


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def madrid_time(moment: datetime) -> datetime:
    """The instant as Madrid wall time, keeping its offset."""
    return moment.astimezone(STUDIO_TIMEZONE)


class ExportStudy:
    def __init__(
        self,
        open_reader: Callable[[], AbstractContextManager[StudySnapshotReader]],
        open_audit: Callable[[], AbstractContextManager[AuditLog]],
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._open_reader = open_reader
        self._open_audit = open_audit
        self._clock = clock

    def execute(self, context: RequestContext, export_format: ExportFormat) -> StudyExport:
        action = f"export_{export_format.value}"
        try:
            require(context, Action.EXPORT_STUDY)
        except NotPermitted as error:
            with self._open_audit() as log:
                audit(
                    log,
                    context,
                    entity=AUDIT_ENTITY,
                    entity_id=context.study_id,
                    action=action,
                    new_value={"error": error.code},
                    outcome=Outcome.REJECTED,
                )
            raise
        with self._open_reader() as reader:
            snapshot = reader.read()
        with self._open_audit() as log:
            audit(
                log,
                context,
                entity=AUDIT_ENTITY,
                entity_id=context.study_id,
                action=action,
                new_value={"counts": snapshot.counts()},
            )
        return StudyExport(snapshot, madrid_time(self._clock()))

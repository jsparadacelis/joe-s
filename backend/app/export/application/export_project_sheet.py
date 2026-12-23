"""Export the project sheet as a PDF (RGB-44).

Same authority and the same audit as the study export. The sheet is the one the screen shows:
the live one in phase 1 and the frozen version 1 afterwards.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime, timezone

from backend.app.access.application.guard import require
from backend.app.access.domain.actions import Action
from backend.app.access.domain.errors import NotPermitted
from backend.app.audit.application.record import audit
from backend.app.audit.domain.event import Outcome
from backend.app.audit.domain.ports import AuditLog
from backend.app.export.application.export_study import madrid_time
from backend.app.export.domain.ports import SheetPdfRenderer, SheetReader
from backend.app.study.domain.context import RequestContext

AUDIT_ENTITY = "project_sheet"
AUDIT_ACTION = "export_pdf"


@dataclass(frozen=True)
class SheetPdf:
    code: str
    content: bytes
    exported_at: datetime


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class ExportProjectSheet:
    def __init__(
        self,
        open_reader: Callable[[], AbstractContextManager[SheetReader]],
        renderer: SheetPdfRenderer,
        open_audit: Callable[[], AbstractContextManager[AuditLog]],
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._open_reader = open_reader
        self._renderer = renderer
        self._open_audit = open_audit
        self._clock = clock

    def execute(self, context: RequestContext, code: str) -> SheetPdf:
        try:
            # Before looking for the project: who may not export learns nothing about the codes.
            require(context, Action.EXPORT_STUDY)
        except NotPermitted as error:
            with self._open_audit() as log:
                audit(
                    log,
                    context,
                    entity=AUDIT_ENTITY,
                    entity_id=code,
                    action=AUDIT_ACTION,
                    new_value={"error": error.code},
                    outcome=Outcome.REJECTED,
                )
            raise
        with self._open_reader() as reader:
            sheet = reader.read(context, code)
        exported_at = madrid_time(self._clock())
        content = self._renderer.render(sheet, exported_at)
        with self._open_audit() as log:
            audit(
                log,
                context,
                entity=AUDIT_ENTITY,
                entity_id=code,
                action=AUDIT_ACTION,
                new_value={"version": "frozen" if sheet.frozen_version else "in_progress"},
            )
        return SheetPdf(code, content, exported_at)

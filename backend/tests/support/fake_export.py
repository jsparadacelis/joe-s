"""In-memory ports of the export (RGB-44): a snapshot of the fake database for one study and
the sheet of one of its projects."""

from __future__ import annotations

from dataclasses import replace
from datetime import date

from backend.app.export.domain.snapshot import EntityRows, StudySnapshot
from backend.app.opportunity.domain.errors import ProjectNotFound, SheetNotFound
from backend.app.opportunity.domain.plan import ProjectType
from backend.app.opportunity.domain.project_sheet import (
    FROZEN_SHEET_VERSION,
    SHEET_PHASE,
    ProjectSheet,
    SheetProject,
    build_sheet,
)
from backend.tests.support.in_memory import FakeDatabase


class FakeStudySnapshot:
    """Only the study's own rows, as row-level security would leave them."""

    def __init__(self, db: FakeDatabase, study_id: str) -> None:
        self._db = db
        self._study_id = study_id

    def read(self) -> StudySnapshot:
        db, study = self._db, self._study_id
        projects = sorted(
            (p for p in db.projects.values() if p.study_id == study), key=lambda p: p.code
        )
        events = [e for e in db.audit_events if e.study_id == study]
        return StudySnapshot(
            study,
            (
                EntityRows("studies", ("id", "name"), ((study, db.studies.get(study)),)),
                EntityRows(
                    "projects",
                    ("code", "name", "current_phase"),
                    tuple((p.code, p.name, p.current_phase) for p in projects),
                ),
                EntityRows(
                    "audit_events",
                    ("user_id", "entity", "action", "outcome"),
                    tuple((e.user_id, e.entity, e.action, e.outcome.value) for e in events),
                ),
            ),
        )


class FakeSheetReader:
    """The sheet the screen would show: live in phase 1, frozen version 1 afterwards."""

    def __init__(self, db: FakeDatabase, study_id: str) -> None:
        self._db = db
        self._study_id = study_id

    def read(self, context, code: str) -> ProjectSheet:
        row = self._db.project_by_code(self._study_id, code)
        if row is None:
            raise ProjectNotFound(code)
        if row.current_phase < SHEET_PHASE:
            raise SheetNotFound()
        project = SheetProject(
            row.id,
            row.code,
            row.current_phase,
            row.name,
            "Cliente (sample)",
            "Madrid (sample)",
            ProjectType.SINGLE_FAMILY_HOUSE,
        )
        sheet = build_sheet(project=project, plan=None, manual=None, as_of=date(2026, 12, 23))
        if row.current_phase > SHEET_PHASE:
            return replace(sheet, frozen_version=FROZEN_SHEET_VERSION)
        return sheet

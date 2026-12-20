"""In-memory adapters of the municipal procedure (RGB-37) and of the pauses it opens and closes.

They mirror `PostgresMunicipal` and `PostgresPauses`: every adapter is scoped to one study, the
database assigns the ids, there is one procedure per project, requirements and tasks keep their
creation order, a requirement links deliverables of its study, a project has at most one open
pause and correcting an issued deliverable moves only its live row to version n+1 (the issued
copies in `deliverable_versions` are never touched).
"""

from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import date, datetime

from backend.app.deliverables.domain.deliverable import Deliverable, DocumentStatus
from backend.app.deliverables.domain.status import Transition as DocumentTransition
from backend.app.municipal.domain.errors import (
    IssuedDeliverableMissing,
    ProcedureNotFound,
    ProjectNotFound,
)
from backend.app.municipal.domain.ports import IssuedDeliverableRef, MunicipalProject
from backend.app.municipal.domain.procedure import (
    MunicipalProcedure,
    Requirement,
    RequirementTask,
)
from backend.app.timing.domain.pause import NewPause, PausableProject, Pause
from backend.tests.support.in_memory import FakeDatabase, ProjectRow, RowRefused


def _new_id() -> str:
    return str(uuid.uuid4())


def _is_uuid(value: object) -> bool:
    try:
        uuid.UUID(str(value))
    except (TypeError, ValueError):
        return False
    return isinstance(value, str)


class _StudyScoped:
    def __init__(self, db: FakeDatabase, study_id: str) -> None:
        self._db = db
        self._study_id = study_id

    def _own_project(self, project_id: str) -> ProjectRow | None:
        project = self._db.projects.get(project_id)
        if project is None or project.study_id != self._study_id:
            return None
        return project


class FakeMunicipal(_StudyScoped):
    def get_project(self, code: str, *, lock: bool = False) -> MunicipalProject | None:
        project = self._db.project_by_code(self._study_id, code)
        if project is None:
            return None
        return MunicipalProject(project.id, project.code, project.study_id, project.current_phase)

    def _own_procedure(self, procedure_id: str) -> MunicipalProcedure | None:
        found = self._db.municipal_procedures.get(procedure_id)
        if found is None or self._own_project(found.project_id) is None:
            return None
        return found

    def _procedure_of_requirement(self, requirement_id: str) -> MunicipalProcedure | None:
        return next(
            (
                procedure
                for procedure in self._db.municipal_procedures.values()
                if self._own_project(procedure.project_id) is not None
                and any(r.id == requirement_id for r in procedure.requirements)
            ),
            None,
        )

    def get(self, project_id: str, *, lock: bool = False) -> MunicipalProcedure | None:
        if self._own_project(project_id) is None:
            return None
        return next(
            (p for p in self._db.municipal_procedures.values() if p.project_id == project_id),
            None,
        )

    def add(self, project_id: str, procedure: MunicipalProcedure) -> MunicipalProcedure:
        if self._own_project(project_id) is None:
            raise ProjectNotFound(project_id)
        if any(p.project_id == project_id for p in self._db.municipal_procedures.values()):
            raise RowRefused(project_id)  # one procedure per project
        saved = replace(procedure, id=_new_id(), project_id=project_id, requirements=())
        self._db.municipal_procedures[saved.id] = saved
        return replace(procedure, id=saved.id, project_id=project_id)

    def save(self, procedure: MunicipalProcedure) -> None:
        stored = self._own_procedure(procedure.id)
        if stored is None:
            return
        # The presentation date and the requirements are written by their own statements.
        self._db.municipal_procedures[stored.id] = replace(
            stored,
            status=procedure.status,
            granted_on=procedure.granted_on,
            license_conditions=tuple(procedure.license_conditions),
            version=procedure.version,
        )

    def _own_deliverable(self, deliverable_id: str) -> Deliverable | None:
        found = self._db.deliverables.get(deliverable_id)
        if found is None or self._own_project(found.project_id) is None:
            return None
        return found

    def add_requirement(self, procedure_id: str, requirement: Requirement) -> Requirement:
        stored = self._own_procedure(procedure_id)
        if stored is None:
            raise ProcedureNotFound()
        for deliverable_id in (
            requirement.issued_deliverable_id,
            requirement.correction_deliverable_id,
        ):
            if self._own_deliverable(deliverable_id) is None:
                raise RowRefused(deliverable_id)  # foreign key within the study
        saved = replace(
            requirement,
            id=_new_id(),
            tasks=tuple(replace(task, id=_new_id()) for task in requirement.tasks),
        )
        self._db.municipal_procedures[stored.id] = replace(
            stored, requirements=(*stored.requirements, saved)
        )
        return saved

    def _replace_requirement(self, requirement_id: str, change) -> None:
        stored = self._procedure_of_requirement(requirement_id)
        if stored is None:
            return
        requirements = tuple(
            change(r) if r.id == requirement_id else r for r in stored.requirements
        )
        self._db.municipal_procedures[stored.id] = replace(stored, requirements=requirements)

    def save_requirement(self, requirement: Requirement) -> None:
        self._replace_requirement(
            requirement.id,
            lambda stored: replace(
                stored,
                status=requirement.status,
                completed_on=requirement.completed_on,
                version=requirement.version,
            ),
        )

    def save_task(self, requirement_id: str, task: RequirementTask) -> None:
        self._replace_requirement(
            requirement_id,
            lambda stored: replace(
                stored,
                tasks=tuple(
                    replace(t, done=task.done) if t.id == task.id else t for t in stored.tasks
                ),
            ),
        )

    def _issued_of(self, project_id: str) -> list[Deliverable]:
        if self._own_project(project_id) is None:
            return []
        return [
            d
            for d in self._db.deliverables.values()
            if d.project_id == project_id and d.status is DocumentStatus.ISSUED
        ]

    def get_issued_deliverable(
        self, project_id: str, deliverable_id: str | None = None
    ) -> IssuedDeliverableRef | None:
        issued = self._issued_of(project_id)
        if deliverable_id is not None:
            found = next((d for d in issued if d.id == deliverable_id), None)
        else:
            # Latest issue first; among equal issue times, the last created.
            ordered = sorted(
                enumerate(issued),
                key=lambda pair: (pair[1].issued_at is not None, pair[1].issued_at, pair[0]),
            )
            found = ordered[-1][1] if ordered else None
        if found is None:
            return None
        return IssuedDeliverableRef(id=found.id, version=found.version, phase=found.phase)

    def open_correction(
        self, project_id: str, deliverable_id: str, actor: str, at: datetime
    ) -> int:
        found = next((d for d in self._issued_of(project_id) if d.id == deliverable_id), None)
        if found is None:
            raise IssuedDeliverableMissing(deliverable_id)
        corrected = found.transition(DocumentTransition.CORRECT, actor=actor, at=at)
        self._db.deliverables[found.id] = corrected
        return corrected.version


class FakePauses(_StudyScoped):
    """The pauses of the timing context that the municipal procedure opens and closes."""

    def get_project(self, code: str, *, lock: bool = True) -> PausableProject | None:
        project = self._db.project_by_code(self._study_id, code)
        if project is None:
            return None
        return PausableProject(
            project.id, project.study_id, project.code, project.current_phase, project.paused
        )

    def _own_pauses(self, project_id: str) -> list[Pause]:
        if self._own_project(project_id) is None:
            return []
        return [p for p in self._db.pauses.values() if p.project_id == project_id]

    def get_open_pause(self, project_id: str) -> Pause | None:
        return next((p for p in self._own_pauses(project_id) if p.is_open), None)

    def add(self, new: NewPause) -> Pause:
        if new.study_id != self._study_id or self._own_project(new.project_id) is None:
            raise RowRefused(new.project_id)
        if self.get_open_pause(new.project_id) is not None:
            raise RowRefused(new.project_id)  # one open pause per project
        pause = Pause(
            id=_new_id(),
            project_id=new.project_id,
            phase=new.phase,
            reason=new.reason,
            started_on=new.started_on,
            expected_resumption=new.expected_resumption,
            opened_by=new.opened_by,
        )
        self._db.pauses[pause.id] = pause
        return pause

    def close(self, pause_id: str, resumed_on: date, closed_by: str) -> Pause:
        stored = self._db.pauses.get(pause_id)
        if stored is None or self._own_project(stored.project_id) is None:
            raise LookupError(pause_id)
        closed = replace(stored, resumed_on=resumed_on, closed_by=closed_by)
        self._db.pauses[pause_id] = closed
        return closed

    def set_paused(self, project_id: str, paused: bool) -> None:
        project = self._own_project(project_id)
        if project is not None:
            project.paused = paused

    def list_pauses(self, project_id: str) -> list[Pause]:
        newest_first = list(reversed(self._own_pauses(project_id)))
        return sorted(newest_first, key=lambda p: p.started_on, reverse=True)

"""In-memory adapters of the documentary contexts: deliverables (RGB-36) and the change log
(RGB-38).

They mirror `PostgresDeliverables`, `PostgresChangeRequests` and
`PostgresDeliverableDirectory`: every adapter is scoped to one study, rows are listed in creation
order, the database assigns the ids and the issued versions of a deliverable are insert-only.
"""

from __future__ import annotations

import uuid
from dataclasses import replace

from backend.app.changes.domain.change_request import ChangeRequest
from backend.app.changes.domain.errors import ProjectNotFound as ChangeProjectNotFound
from backend.app.changes.domain.ports import ChangeProject
from backend.app.deliverables.domain.deliverable import Deliverable
from backend.app.deliverables.domain.errors import ProjectNotFound as DeliverableProjectNotFound
from backend.app.deliverables.domain.ports import DeliverableProject
from backend.tests.support.in_memory import FakeDatabase, ProjectRow, RowRefused


def _new_id() -> str:
    return str(uuid.uuid4())


def _is_uuid(text: str) -> bool:
    try:
        uuid.UUID(text)
    except (TypeError, ValueError):
        return False
    return True


class _StudyScoped:
    def __init__(self, db: FakeDatabase, study_id: str) -> None:
        self._db = db
        self._study_id = study_id

    def _own_project(self, project_id: str) -> ProjectRow | None:
        project = self._db.projects.get(project_id)
        if project is None or project.study_id != self._study_id:
            return None
        return project

    def _by_code(self, code: str) -> ProjectRow | None:
        return self._db.project_by_code(self._study_id, code)


class FakeDeliverables(_StudyScoped):
    def get_project(self, code: str, *, lock: bool = False) -> DeliverableProject | None:
        project = self._by_code(code)
        if project is None:
            return None
        return DeliverableProject(project.id, project.code, project.current_phase)

    def list(self, project_id: str) -> list[Deliverable]:
        if self._own_project(project_id) is None:
            return []
        return [d for d in self._db.deliverables.values() if d.project_id == project_id]

    def get(
        self, project_id: str, deliverable_id: str, *, lock: bool = False
    ) -> Deliverable | None:
        if self._own_project(project_id) is None:
            return None
        found = self._db.deliverables.get(deliverable_id)
        return found if found is not None and found.project_id == project_id else None

    def add(self, project_id: str, deliverable: Deliverable) -> Deliverable:
        if self._own_project(project_id) is None:
            raise DeliverableProjectNotFound(project_id)
        saved = replace(deliverable, id=_new_id(), project_id=project_id)
        self._db.deliverables[saved.id] = saved
        return saved

    def save(self, deliverable: Deliverable) -> None:
        stored = self._db.deliverables.get(deliverable.id)
        if stored is None or self._own_project(stored.project_id) is None:
            return
        # The author and the project are written once, at creation.
        self._db.deliverables[deliverable.id] = replace(
            deliverable, author=stored.author, project_id=stored.project_id
        )

    def save_version(self, deliverable: Deliverable) -> None:
        if self._own_project(deliverable.project_id) is None:
            return
        versions = self._db.deliverable_versions.setdefault(deliverable.id, [])
        if any(version.version == deliverable.version for version in versions):
            raise RowRefused(f"{deliverable.id} v{deliverable.version}")
        versions.append(deliverable)

    def versions(self, deliverable_id: str) -> list[Deliverable]:
        stored = self._db.deliverable_versions.get(deliverable_id, [])
        owned = [v for v in stored if self._own_project(v.project_id) is not None]
        return sorted(owned, key=lambda version: version.version)


class FakeDeliverableDirectory(_StudyScoped):
    def deliverable_ids(self, project_id: str) -> frozenset[str]:
        if self._own_project(project_id) is None:
            return frozenset()
        return frozenset(d.id for d in self._db.deliverables.values() if d.project_id == project_id)


class FakeChangeRequests(_StudyScoped):
    def get_project(self, code: str, *, lock: bool = False) -> ChangeProject | None:
        project = self._by_code(code)
        if project is None:
            return None
        return ChangeProject(project.id, project.code, project.current_phase)

    def list(self, project_id: str) -> list[ChangeRequest]:
        if self._own_project(project_id) is None:
            return []
        return [c for c in self._db.change_requests.values() if c.project_id == project_id]

    def get(
        self, project_id: str, change_request_id: str, *, lock: bool = False
    ) -> ChangeRequest | None:
        if not _is_uuid(change_request_id) or self._own_project(project_id) is None:
            return None
        found = self._db.change_requests.get(change_request_id)
        return found if found is not None and found.project_id == project_id else None

    def add(self, project_id: str, change: ChangeRequest) -> ChangeRequest:
        if self._own_project(project_id) is None:
            raise ChangeProjectNotFound(project_id)
        saved = replace(change, id=_new_id(), project_id=project_id)
        self._db.change_requests[saved.id] = saved
        return saved

    def save(self, change: ChangeRequest) -> None:
        stored = self._db.change_requests.get(change.id)
        if stored is None or self._own_project(stored.project_id) is None:
            return
        self._db.change_requests[change.id] = replace(change, project_id=stored.project_id)

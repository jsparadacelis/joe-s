"""In-memory adapters of the tasks context (RGB-40): tasks, weekly commitments and the
project's WIP limit.

They mirror `PostgresTasks`: every adapter is scoped to one study, ids that are not uuids find
nothing, rows are listed in creation order, saving changes only the mutable fields and a
missing project raises `ProjectNotFound`.
"""

from __future__ import annotations

import uuid
from dataclasses import replace
from datetime import date

from backend.app.tasks.domain.commitment import Commitment
from backend.app.tasks.domain.errors import ProjectNotFound
from backend.app.tasks.domain.ports import TaskProject
from backend.app.tasks.domain.task import Task
from backend.app.tasks.infrastructure.ids import is_uuid
from backend.tests.support.in_memory import FakeDatabase, ProjectRow


class FakeTasks:
    def __init__(self, db: FakeDatabase, study_id: str) -> None:
        self._db = db
        self._study_id = study_id

    def _own_project(self, project_id: str) -> ProjectRow | None:
        project = self._db.projects.get(project_id)
        if project is None or project.study_id != self._study_id:
            return None
        return project

    def get_project(self, code: str, *, lock: bool = False) -> TaskProject | None:
        project = self._db.project_by_code(self._study_id, code)
        if project is None:
            return None
        return TaskProject(project.id, project.code, project.current_phase, project.wip_limit)

    def set_wip_limit(self, project_id: str, limit: int) -> None:
        project = self._own_project(project_id)
        if project is None:
            return
        project.wip_limit = limit

    def list_tasks(self, project_id: str) -> list[Task]:
        if self._own_project(project_id) is None:
            return []
        return [task for task in self._db.project_tasks.values() if task.project_id == project_id]

    def get_task(self, project_id: str, task_id: str, *, lock: bool = False) -> Task | None:
        if not is_uuid(task_id) or self._own_project(project_id) is None:
            return None
        found = self._db.project_tasks.get(task_id)
        if found is None or found.project_id != project_id:
            return None
        return found

    def add_task(self, project_id: str, task: Task) -> Task:
        if self._own_project(project_id) is None:
            raise ProjectNotFound(project_id)
        saved = replace(task, id=str(uuid.uuid4()), project_id=project_id)
        self._db.project_tasks[saved.id] = saved
        return saved

    def save_task(self, task: Task) -> None:
        stored = self._db.project_tasks.get(task.id)
        if stored is None or self._own_project(stored.project_id) is None:
            return
        self._db.project_tasks[task.id] = replace(
            stored,
            title=task.title,
            assignee_id=task.assignee_id,
            status=task.status,
            discard_reason=task.discard_reason,
            completed_on=task.completed_on,
            version=task.version,
        )

    def is_member(self, member_id: str) -> bool:
        member = self._db.study_members.get(member_id) if is_uuid(member_id) else None
        if member is None:
            return False
        study_id, status = member
        return study_id == self._study_id and status != "revoked"

    def list_commitments(self, project_id: str) -> list[Commitment]:
        if self._own_project(project_id) is None:
            return []
        return [
            commitment
            for commitment in self._db.task_commitments.values()
            if commitment.project_id == project_id
        ]

    def get_commitment(
        self,
        project_id: str,
        task_id: str,
        week_start: date,
        *,
        lock: bool = False,
    ) -> Commitment | None:
        if not is_uuid(task_id) or self._own_project(project_id) is None:
            return None
        return next(
            (
                commitment
                for commitment in self._db.task_commitments.values()
                if commitment.project_id == project_id
                and commitment.task_id == task_id
                and commitment.week_start == week_start
            ),
            None,
        )

    def add_commitment(self, project_id: str, commitment: Commitment) -> Commitment:
        if self._own_project(project_id) is None:
            raise ProjectNotFound(project_id)
        saved = replace(commitment, id=str(uuid.uuid4()), project_id=project_id)
        self._db.task_commitments[saved.id] = saved
        return saved

    def save_commitment(self, commitment: Commitment) -> None:
        stored = self._db.task_commitments.get(commitment.id)
        if stored is None or self._own_project(stored.project_id) is None:
            return
        self._db.task_commitments[commitment.id] = replace(
            stored,
            committed_by=commitment.committed_by,
            committed_at=commitment.committed_at,
            withdrawn_at=commitment.withdrawn_at,
            miss_cause=commitment.miss_cause,
            cause_recorded_by=commitment.cause_recorded_by,
            cause_recorded_at=commitment.cause_recorded_at,
            version=commitment.version,
        )

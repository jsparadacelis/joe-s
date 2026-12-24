"""Task of a project's phase board (RGB-40). Pure rules, no I/O, no AI.

A task is born `todo` in the project's current phase. `start` moves it to `in_progress`;
`finish` marks it `done` on the studio calendar day; `return` puts it back in `todo`; `reopen`
returns a done task to `in_progress` only during the same week it was finished; `discard`
needs a reason and is terminal. Tasks of an earlier phase are read only and a task never
changes the phase of its project.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from dataclasses import dataclass, replace
from datetime import date
from enum import Enum
from typing import Any

from backend.app.shared.text import is_storable
from backend.app.tasks.domain.errors import (
    InvalidField,
    InvalidTransition,
    TaskLocked,
)

__all__ = [
    "REASON_LIMIT",
    "TITLE_LIMIT",
    "Task",
    "TaskPermissions",
    "TaskStatus",
    "TaskTransition",
    "allowed_transitions",
    "permissions_for",
]

TITLE_LIMIT = 300
REASON_LIMIT = 1000
WIP_MIN = 1
WIP_MAX = 20
DEFAULT_WIP_LIMIT = 4
EDITABLE_FIELDS = ("title", "assignee_id")


class TaskStatus(str, Enum):
    TODO = "todo"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    DISCARDED = "discarded"


class TaskTransition(str, Enum):
    START = "start"
    FINISH = "finish"
    RETURN = "return"
    REOPEN = "reopen"
    DISCARD = "discard"


def required_text(field: str, value: Any, limit: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InvalidField(field, "es obligatorio")
    text = value.strip()
    if not is_storable(text):
        raise InvalidField(field, "contiene caracteres no permitidos")
    if len(text) > limit:
        raise InvalidField(field, f"admite como máximo {limit} caracteres")
    return text


def _phase(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 7:
        raise InvalidField("phase", "debe ser un número entero entre 0 y 7")
    return value


def _assignee(value: Any) -> str | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if not isinstance(value, str):
        raise InvalidField("assignee_id", "debe ser un texto")
    text = value.strip()
    if not is_storable(text):
        raise InvalidField("assignee_id", "contiene caracteres no permitidos")
    return text


def _same_week(first: date, second: date) -> bool:
    return first.isocalendar()[:2] == second.isocalendar()[:2]


@dataclass(frozen=True)
class TaskPermissions:
    """What the person may do with this task; computed by the server, never by the client."""

    can_edit: bool
    actions: tuple[str, ...]
    can_commit_weeks: tuple[date, ...] = ()


def allowed_transitions(task: Task, today: date | None = None) -> frozenset[TaskTransition]:
    if task.status is TaskStatus.TODO:
        return frozenset({TaskTransition.START, TaskTransition.DISCARD})
    if task.status is TaskStatus.IN_PROGRESS:
        return frozenset({TaskTransition.FINISH, TaskTransition.RETURN, TaskTransition.DISCARD})
    if (
        task.status is TaskStatus.DONE
        and task.completed_on is not None
        and today is not None
        and _same_week(task.completed_on, today)
    ):
        return frozenset({TaskTransition.REOPEN})
    return frozenset()


def permissions_for(
    task: Task,
    *,
    can_edit_project: bool,
    current_phase: int,
    today: date,
    committed_weeks: Collection[date] = (),
) -> TaskPermissions:
    """Only the team that edits the project and only on tasks of its current phase."""
    from backend.app.tasks.domain.commitment import committable_weeks

    weeks = committable_weeks(
        task,
        can_edit_project=can_edit_project,
        current_phase=current_phase,
        today=today,
        committed_weeks=committed_weeks,
    )
    if not can_edit_project or task.phase != current_phase:
        return TaskPermissions(can_edit=False, actions=(), can_commit_weeks=weeks)
    allowed = allowed_transitions(task, today)
    return TaskPermissions(
        can_edit=task.status in (TaskStatus.TODO, TaskStatus.IN_PROGRESS),
        actions=tuple(transition.value for transition in TaskTransition if transition in allowed),
        can_commit_weeks=weeks,
    )


@dataclass(frozen=True)
class Task:
    id: str
    project_id: str
    phase: int
    title: str
    assignee_id: str | None
    status: TaskStatus
    discard_reason: str | None
    completed_on: date | None
    created_by: str
    version: int

    @classmethod
    def create(
        cls,
        *,
        project_id: str,
        phase: Any,
        title: Any,
        assignee_id: Any = None,
        created_by: Any,
    ) -> Task:
        if not isinstance(project_id, str) or not project_id.strip():
            raise InvalidField("project_id", "es obligatorio")
        return cls(
            id="",
            project_id=project_id,
            phase=_phase(phase),
            title=required_text("title", title, TITLE_LIMIT),
            assignee_id=_assignee(assignee_id),
            status=TaskStatus.TODO,
            discard_reason=None,
            completed_on=None,
            created_by=required_text("created_by", created_by, 200),
            version=1,
        )

    def edit(self, changes: Mapping[str, Any]) -> Task:
        if self.status not in (TaskStatus.TODO, TaskStatus.IN_PROGRESS):
            raise TaskLocked(self.status)
        if not isinstance(changes, Mapping) or not changes:
            raise InvalidField("fields", "no hay cambios que guardar")
        for name in changes:
            if name not in EDITABLE_FIELDS:
                raise InvalidField(str(name), "no existe o no se puede editar aquí")
        update: dict[str, Any] = {}
        if "title" in changes:
            update["title"] = required_text("title", changes["title"], TITLE_LIMIT)
        if "assignee_id" in changes:
            update["assignee_id"] = _assignee(changes["assignee_id"])
        return replace(self, **update, version=self.version + 1)

    def start(self) -> Task:
        self._check(TaskTransition.START)
        return self._moved(TaskStatus.IN_PROGRESS)

    def finish(self, today: date) -> Task:
        self._check(TaskTransition.FINISH)
        return replace(self, status=TaskStatus.DONE, completed_on=today, version=self.version + 1)

    def return_to_todo(self) -> Task:
        self._check(TaskTransition.RETURN)
        return self._moved(TaskStatus.TODO)

    def reopen(self, today: date) -> Task:
        self._check(TaskTransition.REOPEN, today)
        return replace(
            self,
            status=TaskStatus.IN_PROGRESS,
            completed_on=None,
            version=self.version + 1,
        )

    def discard(self, reason: Any) -> Task:
        self._check(TaskTransition.DISCARD)
        text = required_text("reason", reason, REASON_LIMIT)
        return replace(
            self,
            status=TaskStatus.DISCARDED,
            discard_reason=text,
            version=self.version + 1,
        )

    def _check(self, transition: TaskTransition, today: date | None = None) -> None:
        if transition not in allowed_transitions(self, today):
            raise InvalidTransition(self.status, transition.value)

    def _moved(self, status: TaskStatus) -> Task:
        return replace(self, status=status, version=self.version + 1)

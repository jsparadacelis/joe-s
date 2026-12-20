"""Municipal procedure of a phase-4 project (RGB-37). Pure rules, no I/O, no AI.

presented -> requirement (register requirement with deadline, tasks and a correction
deliverable linked to the issued version) -> corrected (all tasks done) -> requirement again
or granted (license with conditions). presented and corrected wait for the authority while a
`authority_wait` pause is open; requirement and grant close it.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date
from typing import Any

from backend.app.municipal.domain.errors import (
    InvalidField,
    InvalidTransition,
    PendingTasks,
    RequirementNotFound,
    TaskNotFound,
)
from backend.app.municipal.domain.status import (
    MunicipalAction,
    MunicipalStatus,
    RequirementStatus,
)
from backend.app.shared.text import is_storable

TEXT_LIMIT = 2000
TASK_LIMIT = 500
CONDITION_LIMIT = 1000
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")

__all__ = [
    "CONDITION_LIMIT",
    "MunicipalPermissions",
    "MunicipalProcedure",
    "MunicipalStatus",
    "Requirement",
    "RequirementFields",
    "RequirementStatus",
    "RequirementTask",
    "allowed_actions",
    "parse_requirement_fields",
    "permissions_for",
]


def required_text(field: str, value: Any, limit: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InvalidField(field, "es obligatorio")
    text = value.strip()
    if not is_storable(text):
        raise InvalidField(field, "contiene caracteres no permitidos")
    if len(text) > limit:
        raise InvalidField(field, f"admite como máximo {limit} caracteres")
    return text


def parse_date(field: str, value: Any) -> date:
    if isinstance(value, date) and not isinstance(value, bool):
        return value
    if value is None or (isinstance(value, str) and not value.strip()):
        raise InvalidField(field, "es obligatorio")
    if not isinstance(value, str) or not _ISO_DATE.fullmatch(value.strip()):
        raise InvalidField(field, "debe ser una fecha con formato aaaa-mm-dd")
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        raise InvalidField(field, "no es una fecha existente") from None


def _text_list(field: str, value: Any, limit: int) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple)):
        raise InvalidField(field, "debe ser una lista de textos")
    if not value:
        raise InvalidField(field, "debe incluir al menos un elemento")
    return tuple(required_text(field, item, limit) for item in value)


@dataclass(frozen=True)
class RequirementFields:
    description: str
    received_on: date
    due_on: date
    tasks: tuple[str, ...]


def parse_requirement_fields(
    *, description: Any, received_on: Any, due_on: Any, tasks: Any
) -> RequirementFields:
    """Validate and normalise the requirement input; used before touching any deliverable."""
    desc = required_text("description", description, TEXT_LIMIT)
    received = parse_date("received_on", received_on)
    due = parse_date("due_on", due_on)
    if due < received:
        raise InvalidField("due_on", "no puede ser anterior a la fecha de recepción")
    texts = _text_list("tasks", tasks, TASK_LIMIT)
    return RequirementFields(desc, received, due, texts)


@dataclass(frozen=True)
class RequirementTask:
    id: str
    description: str
    done: bool = False


@dataclass(frozen=True)
class Requirement:
    id: str
    description: str
    received_on: date
    due_on: date
    status: RequirementStatus
    completed_on: date | None
    issued_deliverable_id: str
    issued_version: int
    correction_deliverable_id: str
    correction_version: int
    tasks: tuple[RequirementTask, ...]
    version: int = 1

    def with_tasks(self, tasks: tuple[RequirementTask, ...]) -> Requirement:
        return replace(self, tasks=tasks, version=self.version + 1)


@dataclass(frozen=True)
class MunicipalPermissions:
    can_edit_project: bool
    actions: tuple[str, ...]


@dataclass(frozen=True)
class MunicipalProcedure:
    id: str
    project_id: str
    status: MunicipalStatus
    presented_on: date
    granted_on: date | None
    license_conditions: tuple[str, ...]
    requirements: tuple[Requirement, ...]
    version: int

    @classmethod
    def present(cls, *, project_id: str, presented_on: date) -> MunicipalProcedure:
        return cls(
            id="",
            project_id=project_id,
            status=MunicipalStatus.PRESENTED,
            presented_on=presented_on,
            granted_on=None,
            license_conditions=(),
            requirements=(),
            version=1,
        )

    def register_requirement(
        self,
        *,
        description: Any,
        received_on: Any,
        due_on: Any,
        tasks: Any,
        issued_deliverable_id: str,
        issued_version: int,
        correction_deliverable_id: str,
        correction_version: int,
        now: date,
    ) -> tuple[MunicipalProcedure, Requirement]:
        if self.status not in (MunicipalStatus.PRESENTED, MunicipalStatus.CORRECTED):
            raise InvalidTransition(self.status, MunicipalAction.REQUIRE.value)
        fields = parse_requirement_fields(
            description=description, received_on=received_on, due_on=due_on, tasks=tasks
        )
        requirement = Requirement(
            id="",
            description=fields.description,
            received_on=fields.received_on,
            due_on=fields.due_on,
            status=RequirementStatus.OPEN,
            completed_on=None,
            issued_deliverable_id=issued_deliverable_id,
            issued_version=issued_version,
            correction_deliverable_id=correction_deliverable_id,
            correction_version=correction_version,
            tasks=tuple(RequirementTask(id="", description=text) for text in fields.tasks),
            version=1,
        )
        updated = replace(
            self,
            status=MunicipalStatus.REQUIREMENT,
            requirements=(*self.requirements, requirement),
            version=self.version + 1,
        )
        return updated, requirement

    def with_requirement(self, saved: Requirement) -> MunicipalProcedure:
        """Replace the placeholder requirement with the one the database assigned ids to."""
        requirements = list(self.requirements)
        for index, existing in enumerate(requirements):
            if existing is saved or (
                existing.id == saved.id and existing.description == saved.description
            ):
                requirements[index] = saved
                return replace(self, requirements=tuple(requirements))
        # The placeholder is always the last one right after register_requirement.
        if requirements and requirements[-1].id == "":
            requirements[-1] = saved
            return replace(self, requirements=tuple(requirements))
        return self

    def toggle_task(
        self, requirement_id: str, task_id: str, done: Any
    ) -> tuple[MunicipalProcedure, RequirementTask]:
        if self.status is not MunicipalStatus.REQUIREMENT:
            raise InvalidTransition(self.status, MunicipalAction.TOGGLE_TASK.value)
        if not isinstance(done, bool):
            raise InvalidField("done", "debe ser verdadero o falso")
        index, requirement = self._requirement(requirement_id)
        if requirement.status is not RequirementStatus.OPEN:
            raise InvalidTransition(self.status, MunicipalAction.TOGGLE_TASK.value)
        task_index = next(
            (i for i, task in enumerate(requirement.tasks) if task.id == task_id), None
        )
        if task_index is None:
            raise TaskNotFound()
        updated_task = replace(requirement.tasks[task_index], done=done)
        tasks = list(requirement.tasks)
        tasks[task_index] = updated_task
        updated_requirement = requirement.with_tasks(tuple(tasks))
        requirements = list(self.requirements)
        requirements[index] = updated_requirement
        updated = replace(self, requirements=tuple(requirements), version=self.version + 1)
        return updated, updated_task

    def correct(self, requirement_id: str, completed_on: date) -> MunicipalProcedure:
        if self.status is not MunicipalStatus.REQUIREMENT:
            raise InvalidTransition(self.status, MunicipalAction.CORRECT.value)
        index, requirement = self._requirement(requirement_id)
        if requirement.status is not RequirementStatus.OPEN:
            raise InvalidTransition(self.status, MunicipalAction.CORRECT.value)
        pending = sum(1 for task in requirement.tasks if not task.done)
        if pending:
            raise PendingTasks(pending)
        corrected = replace(
            requirement,
            status=RequirementStatus.CORRECTED,
            completed_on=completed_on,
            version=requirement.version + 1,
        )
        requirements = list(self.requirements)
        requirements[index] = corrected
        return replace(
            self,
            status=MunicipalStatus.CORRECTED,
            requirements=tuple(requirements),
            version=self.version + 1,
        )

    def grant(self, conditions: Any, *, granted_on: date) -> MunicipalProcedure:
        if self.status not in (MunicipalStatus.PRESENTED, MunicipalStatus.CORRECTED):
            raise InvalidTransition(self.status, MunicipalAction.GRANT.value)
        texts = _text_list("conditions", conditions, CONDITION_LIMIT)
        return replace(
            self,
            status=MunicipalStatus.GRANTED,
            granted_on=granted_on,
            license_conditions=texts,
            version=self.version + 1,
        )

    def _requirement(self, requirement_id: str) -> tuple[int, Requirement]:
        for index, requirement in enumerate(self.requirements):
            if requirement.id == requirement_id:
                return index, requirement
        raise RequirementNotFound()


def allowed_actions(status: MunicipalStatus) -> tuple[str, ...]:
    if status is MunicipalStatus.PRESENTED:
        return (MunicipalAction.REQUIRE.value, MunicipalAction.GRANT.value)
    if status is MunicipalStatus.REQUIREMENT:
        return (MunicipalAction.CORRECT.value, MunicipalAction.TOGGLE_TASK.value)
    if status is MunicipalStatus.CORRECTED:
        return (MunicipalAction.REQUIRE.value, MunicipalAction.GRANT.value)
    return ()


def permissions_for(
    procedure: MunicipalProcedure, *, can_edit_project: bool
) -> MunicipalPermissions:
    if not can_edit_project:
        return MunicipalPermissions(can_edit_project=False, actions=())
    return MunicipalPermissions(can_edit_project=True, actions=allowed_actions(procedure.status))


def is_authority_waiting(status: MunicipalStatus) -> bool:
    return status in (MunicipalStatus.PRESENTED, MunicipalStatus.CORRECTED)


def requirement_snapshot(requirement: Requirement) -> dict[str, Any]:
    return {
        "id": requirement.id,
        "description": requirement.description,
        "received_on": requirement.received_on.isoformat(),
        "due_on": requirement.due_on.isoformat(),
        "status": requirement.status.value,
        "completed_on": None
        if requirement.completed_on is None
        else requirement.completed_on.isoformat(),
        "issued_deliverable_id": requirement.issued_deliverable_id,
        "issued_version": requirement.issued_version,
        "correction_deliverable_id": requirement.correction_deliverable_id,
        "correction_version": requirement.correction_version,
        "tasks": [
            {"id": task.id, "description": task.description, "done": task.done}
            for task in requirement.tasks
        ],
    }


def iter_requirements(procedure: MunicipalProcedure) -> Iterable[Requirement]:
    return iter(procedure.requirements)

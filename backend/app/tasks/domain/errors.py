"""Errors of the tasks context (RGB-40). Messages are user-facing Spanish text."""

from __future__ import annotations

from enum import Enum
from typing import Any

STATUS_LABELS = {
    "todo": "Por hacer",
    "in_progress": "En curso",
    "done": "Hecha",
    "discarded": "Descartada",
}

TRANSITION_LABELS = {
    "start": "iniciar",
    "finish": "terminar",
    "return": "devolver a por hacer",
    "reopen": "reabrir",
    "discard": "descartar",
}

FIELD_LABELS = {
    "fields": "Cambios",
    "phase": "Fase",
    "title": "Título",
    "assignee_id": "Persona asignada",
    "reason": "Motivo",
    "week_start": "Semana",
    "cause": "Motivo de incumplimiento",
    "limit": "Límite WIP",
}


def _value(status: Any) -> str:
    return status.value if isinstance(status, Enum) else str(status)


class TaskError(Exception):
    """A business rejection; `message` is the Spanish text shown to the person."""

    code = "task_error"

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)

    def details(self) -> dict[str, Any]:
        return {}


class ProjectNotFound(TaskError):
    code = "project_not_found"

    def __init__(self, project_code: str) -> None:
        self.project_code = project_code
        super().__init__(f"No existe el proyecto {project_code}.")


class TaskNotFound(TaskError):
    code = "task_not_found"

    def __init__(self, task_id: str = "") -> None:
        self.task_id = task_id
        super().__init__("No existe la tarea indicada en este proyecto.")


class CommitmentNotFound(TaskError):
    code = "commitment_not_found"

    def __init__(self, task_id: str = "", week_start: Any = None) -> None:
        self.task_id = task_id
        self.week_start = week_start
        super().__init__("No existe el compromiso indicado para esa tarea y semana.")

    def details(self) -> dict[str, Any]:
        return {"task_id": self.task_id, "week_start": self.week_start}


class Forbidden(TaskError):
    code = "forbidden"

    def __init__(self, allowed: list[str]) -> None:
        self.allowed = allowed
        message = "No tienes permiso para modificar las tareas ni los compromisos de este proyecto."
        if allowed:
            message += f" Pueden hacerlo: {', '.join(allowed)}."
        super().__init__(message)

    def details(self) -> dict[str, Any]:
        return {"allowed": self.allowed}


class InvalidField(TaskError):
    code = "invalid_field"

    def __init__(self, field: str, reason: str) -> None:
        self.field = field
        label = FIELD_LABELS.get(field, field)
        super().__init__(f"El campo «{label}» no es válido: {reason}.")
        self.reason = reason

    def details(self) -> dict[str, Any]:
        return {"field": self.field}


class InvalidTransition(TaskError):
    code = "invalid_transition"

    def __init__(self, status: Any, transition: str) -> None:
        self.status = status
        self.transition = transition
        value = _value(status)
        action = TRANSITION_LABELS.get(transition)
        if action is None:
            message = (
                f"No se puede cambiar una tarea en estado "
                f"«{STATUS_LABELS.get(value, value)}»: esa transición no está permitida."
            )
        else:
            message = (
                f"No se puede {action} una tarea en estado "
                f"«{STATUS_LABELS.get(value, value)}»: esa transición no está permitida."
            )
        super().__init__(message)

    def details(self) -> dict[str, Any]:
        return {"status": _value(self.status), "transition": self.transition}


class TaskLocked(TaskError):
    code = "task_locked"

    def __init__(self, status: Any = None) -> None:
        self.status = status
        super().__init__(
            "La tarea está terminada o descartada: no se puede editar. Reábrela en la misma "
            "semana si todavía se puede."
        )

    def details(self) -> dict[str, Any]:
        return {} if self.status is None else {"status": _value(self.status)}


class TaskReadOnly(TaskError):
    code = "task_read_only"

    def __init__(self, phase: int, current_phase: int) -> None:
        self.phase = phase
        self.current_phase = current_phase
        super().__init__(
            "La tarea pertenece a una fase anterior del proyecto: solo se puede consultar."
        )

    def details(self) -> dict[str, Any]:
        return {"phase": self.phase, "current_phase": self.current_phase}


class TaskNotCommittable(TaskError):
    code = "task_not_committable"

    def __init__(self, status: Any) -> None:
        self.status = status
        super().__init__(
            "Solo se pueden comprometer tareas pendientes o en curso; las terminadas y "
            "descartadas no."
        )

    def details(self) -> dict[str, Any]:
        return {"status": _value(self.status)}


class WithdrawalClosed(TaskError):
    code = "withdrawal_closed"

    def __init__(self, week_start: Any) -> None:
        self.week_start = week_start
        super().__init__("El compromiso ya no se puede retirar: solo hasta el jueves de su semana.")

    def details(self) -> dict[str, Any]:
        return {"week_start": str(self.week_start)}


class CommitmentNotActive(TaskError):
    code = "commitment_not_active"

    def __init__(self, week_start: Any = None) -> None:
        self.week_start = week_start
        super().__init__("El compromiso está retirado: no está activo.")

    def details(self) -> dict[str, Any]:
        return {} if self.week_start is None else {"week_start": str(self.week_start)}


class MissCauseTooEarly(TaskError):
    code = "miss_cause_too_early"

    def __init__(self, week_start: Any) -> None:
        self.week_start = week_start
        super().__init__(
            "El motivo de incumplimiento solo se puede registrar desde el viernes de la "
            "semana del compromiso."
        )

    def details(self) -> dict[str, Any]:
        return {"week_start": str(self.week_start)}


class CommitmentAlreadyFulfilled(TaskError):
    code = "commitment_already_fulfilled"

    def __init__(self) -> None:
        super().__init__("El compromiso ya está cumplido: no admite motivo de incumplimiento.")

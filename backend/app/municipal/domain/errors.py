"""Municipal procedure domain errors. Messages are user-facing Spanish text."""

from __future__ import annotations

from typing import Any

from backend.app.municipal.domain.status import MunicipalStatus

STATUS_LABELS = {
    MunicipalStatus.PRESENTED: "Presentado",
    MunicipalStatus.REQUIREMENT: "Con requerimiento",
    MunicipalStatus.CORRECTED: "Corrección presentada",
    MunicipalStatus.GRANTED: "Licencia concedida",
}

ACTION_LABELS = {
    "present": "presentar",
    "require": "registrar un requerimiento",
    "toggle_task": "actualizar una tarea",
    "correct": "subsanar",
    "grant": "conceder la licencia",
}

FIELD_LABELS = {
    "expected_resumption": "Fecha prevista de respuesta",
    "description": "Descripción del requerimiento",
    "received_on": "Fecha de recepción",
    "due_on": "Plazo de subsanación",
    "tasks": "Tareas",
    "deliverable_id": "Entregable emitido",
    "done": "Estado de la tarea",
    "conditions": "Condiciones de la licencia",
    "fields": "Datos",
}


class MunicipalError(Exception):
    """A business rejection; `message` is the Spanish text shown to the person."""

    code = "municipal_error"

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)

    def details(self) -> dict[str, Any]:
        return {}


class ProjectNotFound(MunicipalError):
    code = "project_not_found"

    def __init__(self, project_code: str) -> None:
        self.project_code = project_code
        super().__init__(f"No existe el proyecto {project_code}.")


class ProcedureNotFound(MunicipalError):
    code = "procedure_not_found"

    def __init__(self) -> None:
        super().__init__("El proyecto todavía no tiene un trámite municipal presentado.")


class RequirementNotFound(MunicipalError):
    code = "requirement_not_found"

    def __init__(self) -> None:
        super().__init__("No existe el requerimiento indicado en este trámite.")


class TaskNotFound(MunicipalError):
    code = "task_not_found"

    def __init__(self) -> None:
        super().__init__("No existe la tarea indicada en este requerimiento.")


class Forbidden(MunicipalError):
    code = "forbidden"

    def __init__(self, allowed: list[str]) -> None:
        self.allowed = allowed
        super().__init__(
            "No tienes permiso para modificar el trámite municipal de este proyecto. "
            f"Pueden hacerlo: {', '.join(allowed)}."
        )

    def details(self) -> dict[str, Any]:
        return {"allowed": self.allowed}


class AlreadyPresented(MunicipalError):
    code = "already_presented"

    def __init__(self) -> None:
        super().__init__("El trámite municipal de este proyecto ya está presentado.")


class NotInPhaseFour(MunicipalError):
    code = "not_in_phase_four"

    def __init__(self) -> None:
        super().__init__(
            "El trámite municipal solo se puede gestionar en la fase 4 · Proyecto básico."
        )


class ProjectPaused(MunicipalError):
    code = "project_paused"

    def __init__(self) -> None:
        super().__init__(
            "El proyecto ya tiene una pausa abierta: reanúdala antes de presentar o subsanar."
        )


class InvalidTransition(MunicipalError):
    code = "invalid_transition"

    def __init__(self, status: MunicipalStatus, action: str) -> None:
        self.status = status
        self.action = action
        verb = ACTION_LABELS.get(action, action)
        super().__init__(
            f"No se puede {verb} el trámite municipal en estado «{STATUS_LABELS[status]}»: "
            "esa transición no está permitida."
        )

    def details(self) -> dict[str, Any]:
        return {"status": self.status.value, "action": self.action}


class PendingTasks(MunicipalError):
    code = "pending_tasks"

    def __init__(self, pending: int = 0) -> None:
        self.pending = pending
        super().__init__(
            "Faltan tareas del requerimiento por completar: márcalas como hechas antes de subsanar."
        )

    def details(self) -> dict[str, Any]:
        return {"pending": self.pending}


class IssuedDeliverableMissing(MunicipalError):
    code = "issued_deliverable_missing"

    def __init__(self, deliverable_id: str | None = None) -> None:
        self.deliverable_id = deliverable_id
        if deliverable_id:
            message = "El entregable indicado no existe en este proyecto o no está emitido."
        else:
            message = (
                "El proyecto no tiene ningún entregable emitido: emite el proyecto básico antes "
                "de registrar un requerimiento."
            )
        super().__init__(message)

    def details(self) -> dict[str, Any]:
        return {} if self.deliverable_id is None else {"deliverable_id": self.deliverable_id}


class InvalidField(MunicipalError):
    code = "invalid_field"

    def __init__(self, field: str, reason: str) -> None:
        self.field = field
        label = FIELD_LABELS.get(field, field)
        super().__init__(f"El campo «{label}» no es válido: {reason}.")

    def details(self) -> dict[str, Any]:
        return {"field": self.field}

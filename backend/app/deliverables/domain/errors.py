"""Deliverable-domain errors. Messages are user-facing Spanish text."""

from __future__ import annotations

from typing import Any

from backend.app.deliverables.domain.status import DocumentStatus

STATUS_LABELS = {
    DocumentStatus.DRAFT: "Borrador",
    DocumentStatus.IN_REVIEW: "En revisión",
    DocumentStatus.APPROVED: "Aprobado",
    DocumentStatus.ISSUED: "Emitido",
    DocumentStatus.CORRECTED: "Subsanado",
    DocumentStatus.FINAL: "Final",
    DocumentStatus.ARCHIVED: "Archivado",
}

TRANSITION_LABELS = {
    "submit": "enviar a revisión",
    "return_to_draft": "devolver a borrador",
    "approve": "aprobar",
    "issue": "emitir",
    "correct": "subsanar",
    "finalize": "pasar a final",
    "archive": "archivar",
}


class DeliverableError(Exception):
    """A business rejection; `message` is the Spanish text shown to the person."""

    code = "deliverable_error"

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)

    def details(self) -> dict[str, Any]:
        return {}


class ProjectNotFound(DeliverableError):
    code = "project_not_found"

    def __init__(self, project_code: str) -> None:
        self.project_code = project_code
        super().__init__(f"No existe el proyecto {project_code}.")


class DeliverableNotFound(DeliverableError):
    code = "deliverable_not_found"

    def __init__(self, deliverable_id: str = "") -> None:
        self.deliverable_id = deliverable_id
        super().__init__("No existe el entregable indicado en este proyecto.")


class Forbidden(DeliverableError):
    code = "forbidden"

    def __init__(self, allowed: list[str]) -> None:
        self.allowed = allowed
        super().__init__(
            "No tienes permiso para esta acción sobre el entregable. "
            f"Pueden hacerlo: {', '.join(allowed)}."
        )

    def details(self) -> dict[str, Any]:
        return {"allowed": self.allowed}


class InvalidTransition(DeliverableError):
    code = "invalid_transition"

    def __init__(self, status: DocumentStatus, transition: str) -> None:
        self.status = status
        self.transition = transition
        action = TRANSITION_LABELS.get(transition)
        if action is None:
            message = (
                f"No se puede cambiar un entregable en estado «{STATUS_LABELS[status]}»: "
                "esa transición no está permitida."
            )
        else:
            message = (
                f"No se puede {action} un entregable en estado «{STATUS_LABELS[status]}»: "
                "esa transición no está permitida."
            )
        super().__init__(message)

    def details(self) -> dict[str, Any]:
        return {"status": self.status.value, "transition": self.transition}


class DeliverableLocked(DeliverableError):
    code = "deliverable_locked"

    def __init__(self, status: DocumentStatus) -> None:
        self.status = status
        super().__init__(
            "El entregable está emitido o cerrado: no se puede modificar. "
            "Para corregirlo, abre una versión nueva subsanándolo."
        )

    def details(self) -> dict[str, Any]:
        return {"status": self.status.value}


FIELD_LABELS = {"name": "Nombre", "folder_link": "Enlace", "fields": "Cambios"}


class InvalidField(DeliverableError):
    code = "invalid_field"

    def __init__(self, field: str, reason: str) -> None:
        self.field = field
        label = FIELD_LABELS.get(field, field)
        super().__init__(f"El campo «{label}» no es válido: {reason}.")

    def details(self) -> dict[str, Any]:
        return {"field": self.field}


class InvalidLink(InvalidField):
    code = "invalid_link"

    def __init__(self) -> None:
        super().__init__("folder_link", "debe empezar por http:// o https:// e incluir el dominio")

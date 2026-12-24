"""Change-request errors. Messages are user-facing Spanish text."""

from __future__ import annotations

from typing import Any

from backend.app.changes.domain.status import ChangeStatus

STATUS_LABELS = {
    ChangeStatus.PROPOSED: "Propuesto",
    ChangeStatus.ANALYZED: "Analizado",
    ChangeStatus.APPROVED: "Aprobado",
    ChangeStatus.REJECTED: "Rechazado",
    ChangeStatus.IMPLEMENTED: "Implantado",
}

TRANSITION_LABELS = {
    "analyze": "analizar",
    "approve": "aprobar",
    "reject": "rechazar",
    "implement": "implantar",
}

FIELD_LABELS = {
    "origin": "Origen",
    "cause": "Causa",
    "description": "Descripción",
    "impact": "Impacto",
    "impact.scope": "Impacto en el alcance",
    "impact.design": "Impacto en el diseño",
    "impact.regulation": "Impacto en la normativa",
    "impact.schedule": "Impacto en el plazo",
    "impact.documentation": "Impacto en la documentación",
    "options": "Opciones estudiadas",
    "recommendation": "Recomendación",
    "decision": "Decisión",
    "affected_documents": "Documentos afectados",
    "decision_date": "Fecha de la decisión",
    "decision_medium": "Medio de la decisión",
    "fields": "Cambios",
}


class ChangeError(Exception):
    """A business rejection; `message` is the Spanish text shown to the person."""

    code = "change_error"

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)

    def details(self) -> dict[str, Any]:
        return {}


class ProjectNotFound(ChangeError):
    code = "project_not_found"

    def __init__(self, project_code: str) -> None:
        self.project_code = project_code
        super().__init__(f"No existe el proyecto {project_code}.")


class ChangeRequestNotFound(ChangeError):
    code = "change_request_not_found"

    def __init__(self, change_request_id: str = "") -> None:
        self.change_request_id = change_request_id
        super().__init__("No existe el cambio indicado en este proyecto.")


class Forbidden(ChangeError):
    code = "forbidden"

    def __init__(self, allowed: list[str]) -> None:
        self.allowed = allowed
        super().__init__(
            "No tienes permiso para esta acción sobre el cambio. "
            f"Pueden hacerlo: {', '.join(allowed)}."
        )

    def details(self) -> dict[str, Any]:
        return {"allowed": self.allowed}


class InvalidTransition(ChangeError):
    code = "invalid_transition"

    def __init__(self, status: ChangeStatus, transition: str) -> None:
        self.status = status
        self.transition = transition
        action = TRANSITION_LABELS.get(transition)
        if action is None:
            message = (
                f"No se puede cambiar un cambio en estado «{STATUS_LABELS[status]}»: "
                "esa transición no está permitida."
            )
        else:
            message = (
                f"No se puede {action} un cambio en estado «{STATUS_LABELS[status]}»: "
                "esa transición no está permitida."
            )
        super().__init__(message)

    def details(self) -> dict[str, Any]:
        return {"status": self.status.value, "transition": self.transition}


class ChangeRequestLocked(ChangeError):
    code = "change_request_locked"

    def __init__(self, status: ChangeStatus) -> None:
        self.status = status
        super().__init__(f"El cambio está «{STATUS_LABELS[status]}»: ya no se puede modificar.")

    def details(self) -> dict[str, Any]:
        return {"status": self.status.value}


class InvalidField(ChangeError):
    code = "invalid_field"

    def __init__(self, field: str, reason: str) -> None:
        self.field = field
        label = FIELD_LABELS.get(field, field)
        super().__init__(f"El campo «{label}» no es válido: {reason}.")

    def details(self) -> dict[str, Any]:
        return {"field": self.field}

"""Business rejections of the lifecycle. Messages are user-facing Spanish text."""

from __future__ import annotations

from typing import Any


class BusinessError(Exception):
    code = "error_de_negocio"

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)

    def details(self) -> dict[str, Any]:
        return {}


class NoAuthority(BusinessError):
    code = "no_authority"

    def __init__(self, phase: int, allowed: list[str]) -> None:
        self.phase = phase
        self.allowed = allowed
        super().__init__(
            f"No tienes autoridad para esta acción en la fase {phase}. "
            f"Pueden hacerlo: {', '.join(allowed)}."
        )

    def details(self) -> dict[str, Any]:
        return {"allowed": self.allowed}


class IncompleteDeliverable(BusinessError):
    code = "incomplete_deliverable"

    def __init__(self, missing: list[str]) -> None:
        self.missing = missing
        super().__init__(f"El entregable de salida no está listo. Falta: {', '.join(missing)}.")

    def details(self) -> dict[str, Any]:
        return {"missing": self.missing}


class NoNextPhase(BusinessError):
    code = "no_next_phase"

    def __init__(self) -> None:
        super().__init__("El proyecto ya está en la última fase (Cierre): no hay fase siguiente.")


class ProjectPaused(BusinessError):
    code = "project_paused"

    def __init__(self) -> None:
        super().__init__("El proyecto está en pausa: no se puede promover hasta reanudarlo.")


class ProjectDiscarded(BusinessError):
    """The studio already decided not to pursue this opportunity (RGB-16 audit fix)."""

    code = "project_discarded"

    def __init__(self, reason: str | None) -> None:
        self.reason = reason
        message = (
            "La oportunidad está descartada: se decidió no perseguirla y no se puede promover."
        )
        if (reason or "").strip():
            message = f"{message} Motivo: {reason}."
        super().__init__(message)

    def details(self) -> dict[str, Any]:
        return {} if self.reason is None else {"reason": self.reason}


class ActionNotAllowed(BusinessError):
    code = "action_not_allowed"

    def __init__(self, action: str) -> None:
        super().__init__(
            "No perseguir solo es posible en la fase 0 (Oportunidad)."
            if action == "do_not_pursue"
            else f"La acción {action} no está permitida en esta fase."
        )


class ReasonRequired(BusinessError):
    code = "reason_required"

    def __init__(self, action: str) -> None:
        super().__init__(f"La acción «{action.replace('_', ' ')}» exige un motivo.")


class NoMilestoneAuthority(NoAuthority):
    """The person may not change the project's next milestone (RGB-11)."""

    def __init__(self, allowed: list[str]) -> None:
        self.phase = None
        self.allowed = allowed
        BusinessError.__init__(
            self,
            "No tienes autoridad para cambiar el próximo hito de este proyecto. "
            f"Pueden hacerlo: {', '.join(allowed)}.",
        )


MILESTONE_FIELD_LABELS = {"name": "Nombre", "due_on": "Fecha"}


class MilestoneFieldError(BusinessError):
    """A problem with one field of the next milestone; `field` names it."""

    code = "invalid_field"

    def __init__(self, field: str, message: str) -> None:
        self.field = field
        super().__init__(message)

    def details(self) -> dict[str, Any]:
        return {"field": self.field}


class RequiredMilestoneField(MilestoneFieldError):
    code = "required_field"

    def __init__(self, field: str) -> None:
        super().__init__(field, f"El campo «{MILESTONE_FIELD_LABELS[field]}» es obligatorio.")


class InvalidMilestoneField(MilestoneFieldError):
    code = "invalid_field"

    def __init__(self, field: str, reason: str) -> None:
        super().__init__(
            field, f"El campo «{MILESTONE_FIELD_LABELS[field]}» no es válido: {reason}."
        )


class ProjectNotFound(Exception):
    code = "project_not_found"

    def __init__(self, project_code: str) -> None:
        self.project_code = project_code
        super().__init__(f"No existe el proyecto {project_code}.")

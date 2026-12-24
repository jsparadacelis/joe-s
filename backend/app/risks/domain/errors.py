"""Errors of the risks context (RGB-39). Messages are user-facing Spanish text."""

from __future__ import annotations

from enum import Enum
from typing import Any

STATUS_LABELS = {
    "proposed": "Propuesto",
    "open": "Abierto",
    "closed": "Cerrado",
    "dismissed": "Descartado",
}

TRANSITION_LABELS = {
    "accept": "aceptar",
    "dismiss": "descartar",
    "close": "cerrar",
    "occur": "marcar como ocurrido",
}

FIELD_LABELS = {
    "fields": "Cambios",
    "kind": "Tipo",
    "description": "Descripción",
    "impact": "Impacto",
    "owner_id": "Propietario",
    "response": "Respuesta",
    "review_on": "Fecha de revisión",
    "reason": "Motivo",
    "alert_code": "Alerta",
    "summary": "Qué se decidió",
    "decided_by": "Quién decidió",
    "decided_on": "Fecha de la decisión",
    "supersedes": "Decisión sustituida",
}


def _value(status: Any) -> str:
    return status.value if isinstance(status, Enum) else str(status)


class RiskError(Exception):
    """A business rejection; `message` is the Spanish text shown to the person."""

    code = "risk_error"

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)

    def details(self) -> dict[str, Any]:
        return {}


class ProjectNotFound(RiskError):
    code = "project_not_found"

    def __init__(self, project_code: str) -> None:
        self.project_code = project_code
        super().__init__(f"No existe el proyecto {project_code}.")


class RiskNotFound(RiskError):
    code = "risk_not_found"

    def __init__(self, risk_id: str = "") -> None:
        self.risk_id = risk_id
        super().__init__("No existe el riesgo o la incidencia indicada en este proyecto.")


class DecisionNotFound(RiskError):
    code = "decision_not_found"

    def __init__(self, decision_id: str = "") -> None:
        self.decision_id = decision_id
        super().__init__("No existe la decisión indicada en este proyecto.")


class Forbidden(RiskError):
    code = "forbidden"

    def __init__(self, allowed: list[str]) -> None:
        self.allowed = allowed
        super().__init__(
            "No tienes permiso para modificar los riesgos ni las decisiones de este proyecto. "
            f"Pueden hacerlo: {', '.join(allowed)}."
        )

    def details(self) -> dict[str, Any]:
        return {"allowed": self.allowed}


class InvalidField(RiskError):
    code = "invalid_field"

    def __init__(self, field: str, reason: str) -> None:
        self.field = field
        label = FIELD_LABELS.get(field, field)
        super().__init__(f"El campo «{label}» no es válido: {reason}.")

    def details(self) -> dict[str, Any]:
        return {"field": self.field}


class InvalidTransition(RiskError):
    code = "invalid_transition"

    def __init__(self, status: Any, transition: str) -> None:
        self.status = status
        self.transition = transition
        value = _value(status)
        action = TRANSITION_LABELS.get(transition)
        if action is None:
            message = (
                f"No se puede cambiar un elemento en estado "
                f"«{STATUS_LABELS.get(value, value)}»: esa transición no está permitida."
            )
        else:
            message = (
                f"No se puede {action} un elemento en estado "
                f"«{STATUS_LABELS.get(value, value)}»: esa transición no está permitida."
            )
        super().__init__(message)

    def details(self) -> dict[str, Any]:
        return {"status": _value(self.status), "transition": self.transition}


class RiskLocked(RiskError):
    code = "risk_locked"

    def __init__(self, status: Any) -> None:
        self.status = status
        super().__init__(
            "El riesgo o la incidencia está cerrado o descartado: no se puede modificar. "
            "Si vuelve a hacer falta, registra uno nuevo."
        )

    def details(self) -> dict[str, Any]:
        return {"status": _value(self.status)}


class UnknownAlert(RiskError):
    code = "unknown_alert"

    def __init__(self, alert_code: str) -> None:
        self.alert_code = alert_code
        super().__init__(
            "La alerta indicada no está vigente en este proyecto: no se puede proponer un "
            "riesgo a partir de ella."
        )

    def details(self) -> dict[str, Any]:
        return {"alert_code": self.alert_code}


class AlertAlreadyProposed(RiskError):
    code = "alert_already_proposed"

    def __init__(self, alert_code: str) -> None:
        self.alert_code = alert_code
        super().__init__(
            "Esta alerta ya tiene un riesgo propuesto o abierto en el proyecto: revísalo en el "
            "registro en lugar de proponer otro."
        )

    def details(self) -> dict[str, Any]:
        return {"alert_code": self.alert_code}


class DecisionAlreadySuperseded(RiskError):
    code = "decision_already_superseded"

    def __init__(self, decision_id: str) -> None:
        self.decision_id = decision_id
        super().__init__(
            "Esa decisión ya fue sustituida por otra: sustituye la más reciente en su lugar."
        )

    def details(self) -> dict[str, Any]:
        return {"decision_id": self.decision_id}

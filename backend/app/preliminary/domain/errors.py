"""Preliminary-package errors. Messages are user-facing Spanish text."""

from __future__ import annotations

from backend.app.lifecycle.domain.errors import IncompleteDeliverable

PACKAGE_FIELD_LABELS = {
    "alternatives": "Alternativas estudiadas",
    "target_cost": "Coste objetivo",
    "materiality_links": "Materialidad e imágenes",
    "client_approval": "Aprobación del cliente",
}


class ProjectNotFound(Exception):
    code = "project_not_found"

    def __init__(self, project_code: str) -> None:
        self.project_code = project_code
        self.message = f"No existe el proyecto {project_code}."
        super().__init__(self.message)


class PackageNotFound(Exception):
    code = "package_not_found"

    def __init__(self) -> None:
        self.message = (
            "El proyecto aún no tiene paquete de anteproyecto: se prepara en la fase 3 "
            "(Anteproyecto)."
        )
        super().__init__(self.message)


class PackageNotEditable(Exception):
    code = "package_not_editable"

    def __init__(self) -> None:
        self.message = (
            "El paquete de anteproyecto solo se puede editar o promover mientras el proyecto "
            "está en la fase 3."
        )
        super().__init__(self.message)


class IncompletePackage(IncompleteDeliverable):
    """What still blocks the promotion. The message only counts the blockers: the labels
    travel in `missing`, so a client that lists them does not repeat them."""

    def __init__(self, missing: list[str]) -> None:
        super().__init__(missing)
        n = len(missing)
        self.message = "El paquete de anteproyecto no está listo para promover: " + (
            "falta 1 requisito." if n == 1 else f"faltan {n} requisitos."
        )
        self.args = (self.message,)


class PromotionRejected(Exception):
    """The promotion service rejected after the package was finalized. Raised (not returned)
    so the unit of work rolls the whole transaction back."""

    def __init__(self, error: Exception) -> None:
        self.error = error
        self.code = error.code  # type: ignore[attr-defined]
        self.message = error.message  # type: ignore[attr-defined]
        super().__init__(self.message)


class InvalidPackageRequest(Exception):
    code = "invalid_request"

    def __init__(self) -> None:
        self.message = (
            "La petición debe incluir «fields» (un objeto) con los cambios del paquete de "
            "anteproyecto."
        )
        super().__init__(self.message)


class PackageFieldError(Exception):
    """A package field problem. `message` is user-facing Spanish text."""

    code = "package_field_error"

    def __init__(self, field: str, message: str) -> None:
        self.field = field
        self.message = message
        super().__init__(message)


class UnknownPackageField(PackageFieldError):
    code = "unknown_field"

    def __init__(self, field: str) -> None:
        super().__init__(field, f"El campo «{field}» no existe o no se puede editar aquí.")


class InvalidPackageField(PackageFieldError):
    code = "invalid_field"

    def __init__(self, field: str, reason: str) -> None:
        super().__init__(
            field, f"El campo «{PACKAGE_FIELD_LABELS.get(field, field)}» no es válido: {reason}."
        )

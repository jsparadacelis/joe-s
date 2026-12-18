"""Public name of the cadastral reference rules inside the `external_data` context.

The rules are a shared kernel (`backend/app/shared/domain/cadastral_reference.py`): the project
sheet context also validates the reference, so it must not import another bounded context.
This module keeps the historical import path of the external data use cases and tests.
"""

from __future__ import annotations

from backend.app.shared.domain.cadastral_reference import (
    LENGTH,
    PLOT_LENGTH,
    InvalidCadastralReference,
    normalize_cadastral_reference,
    validate_cadastral_reference,
)

__all__ = [
    "LENGTH",
    "PLOT_LENGTH",
    "InvalidCadastralReference",
    "normalize_cadastral_reference",
    "validate_cadastral_reference",
]

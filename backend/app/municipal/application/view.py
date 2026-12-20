"""How the municipal procedure is shown: its data plus the permissions of the person asking."""

from __future__ import annotations

from dataclasses import dataclass

from backend.app.municipal.domain.errors import MunicipalError
from backend.app.municipal.domain.procedure import (
    MunicipalPermissions,
    MunicipalProcedure,
    permissions_for,
)


@dataclass(frozen=True)
class MunicipalView:
    procedure: MunicipalProcedure
    permissions: MunicipalPermissions


@dataclass(frozen=True)
class MunicipalResult:
    procedure: MunicipalView | None
    error: MunicipalError | None


def view_for(procedure: MunicipalProcedure, *, can_edit_project: bool) -> MunicipalView:
    return MunicipalView(procedure, permissions_for(procedure, can_edit_project=can_edit_project))

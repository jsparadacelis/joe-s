"""How the municipal procedure is shown: its data plus the permissions of the person asking."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

from backend.app.municipal.domain.errors import MunicipalError
from backend.app.municipal.domain.procedure import (
    MunicipalPermissions,
    MunicipalProcedure,
    MunicipalStatus,
    permissions_for,
)

# Presented or corrected: the procedure waits for the authority's answer.
AWAITING_ANSWER = frozenset({MunicipalStatus.PRESENTED, MunicipalStatus.CORRECTED})


@dataclass(frozen=True)
class MunicipalView:
    procedure: MunicipalProcedure
    permissions: MunicipalPermissions
    # While the authority answer is awaited: the expected date of its open pause.
    expected_answer: date | None = None


@dataclass(frozen=True)
class MunicipalResult:
    procedure: MunicipalView | None
    error: MunicipalError | None


def view_for(
    procedure: MunicipalProcedure,
    *,
    can_edit_project: bool,
    expected_answer: date | None = None,
) -> MunicipalView:
    return MunicipalView(
        procedure,
        permissions_for(procedure, can_edit_project=can_edit_project),
        expected_answer if procedure.status in AWAITING_ANSWER else None,
    )

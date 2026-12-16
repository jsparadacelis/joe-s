"""How a change request is shown: its data plus the permissions of the person asking."""

from __future__ import annotations

from dataclasses import dataclass

from backend.app.changes.domain.change_request import (
    ChangeRequest,
    ChangeRequestPermissions,
    permissions_for,
)


@dataclass(frozen=True)
class ChangeRequestView:
    change_request: ChangeRequest
    permissions: ChangeRequestPermissions


def view_for(change: ChangeRequest, *, editor: bool, decider: bool) -> ChangeRequestView:
    return ChangeRequestView(
        change,
        permissions_for(change, can_edit_project=editor, can_record_decision=decider),
    )

"""How a deliverable is shown: its data plus the permissions of the person asking."""

from __future__ import annotations

from dataclasses import dataclass

from backend.app.deliverables.domain.deliverable import (
    Deliverable,
    DeliverablePermissions,
    permissions_for,
)


@dataclass(frozen=True)
class DeliverableView:
    deliverable: Deliverable
    permissions: DeliverablePermissions


def view_for(
    deliverable: Deliverable,
    *,
    editor: bool,
    approver: bool,
    issuer: bool,
) -> DeliverableView:
    return DeliverableView(
        deliverable,
        permissions_for(
            deliverable,
            can_edit_project=editor,
            can_approve=approver,
            can_issue=issuer,
        ),
    )

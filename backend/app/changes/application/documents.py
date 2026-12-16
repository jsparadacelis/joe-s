"""The affected documents that name a deliverable must name one of the same project."""

from __future__ import annotations

from backend.app.changes.domain.change_request import ChangeRequest, is_deliverable_id
from backend.app.changes.domain.errors import InvalidField
from backend.app.changes.domain.ports import DeliverableDirectory


def check_deliverables(change: ChangeRequest, directory: DeliverableDirectory) -> None:
    """Raise `InvalidField` when a deliverable id is not of the change's project."""
    named = {document for document in change.affected_documents if is_deliverable_id(document)}
    if not named:
        return
    if not named <= directory.deliverable_ids(change.project_id):
        raise InvalidField(
            "affected_documents", "hay un entregable que no pertenece a este proyecto"
        )

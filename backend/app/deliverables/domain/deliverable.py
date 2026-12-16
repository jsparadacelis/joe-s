"""The deliverable of a project: working documents (memory, plans, reports) with the PRD's
documentary lifecycle. Pure rules, no I/O, no AI.

draft -> in review -> approved -> issued -> corrected (opens version n+1) -> final, and
draft / in review / approved / final -> archived. The issued version is never rewritten: a
correction opens a new working version from the issued data.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import datetime
from enum import Enum
from typing import Any
from urllib.parse import urlsplit

from backend.app.deliverables.domain.errors import (
    DeliverableLocked,
    InvalidField,
    InvalidLink,
    InvalidTransition,
)
from backend.app.deliverables.domain.status import DocumentStatus, Transition
from backend.app.shared.text import is_storable

__all__ = [
    "Deliverable",
    "DeliverablePermissions",
    "DocumentStatus",
    "Transition",
    "allowed_transitions",
    "is_web_link",
    "permissions_for",
    "required_permission",
]

NAME_LIMIT = 300
PHASE_RANGE = (0, 7)
LOCKED_STATUSES = frozenset({DocumentStatus.ISSUED, DocumentStatus.FINAL, DocumentStatus.ARCHIVED})
_WHITESPACE = re.compile(r"\s")


class TransitionPermission(str, Enum):
    """Who performs the act, resolved by the central policy (`access.domain.policy`)."""

    EDIT_PROJECT = "edit_project"
    APPROVE_DOCUMENT = "approve_document"
    ISSUE_DOCUMENT = "issue_document"


@dataclass(frozen=True)
class TransitionRule:
    sources: frozenset[DocumentStatus]
    target: DocumentStatus
    permission: TransitionPermission


TRANSITIONS: dict[Transition, TransitionRule] = {
    Transition.SUBMIT: TransitionRule(
        frozenset({DocumentStatus.DRAFT, DocumentStatus.CORRECTED}),
        DocumentStatus.IN_REVIEW,
        TransitionPermission.EDIT_PROJECT,
    ),
    Transition.RETURN_TO_DRAFT: TransitionRule(
        frozenset({DocumentStatus.IN_REVIEW}),
        DocumentStatus.DRAFT,
        TransitionPermission.EDIT_PROJECT,
    ),
    Transition.APPROVE: TransitionRule(
        frozenset({DocumentStatus.IN_REVIEW}),
        DocumentStatus.APPROVED,
        TransitionPermission.APPROVE_DOCUMENT,
    ),
    Transition.ISSUE: TransitionRule(
        frozenset({DocumentStatus.APPROVED}),
        DocumentStatus.ISSUED,
        TransitionPermission.ISSUE_DOCUMENT,
    ),
    Transition.CORRECT: TransitionRule(
        frozenset({DocumentStatus.ISSUED}),
        DocumentStatus.CORRECTED,
        TransitionPermission.EDIT_PROJECT,
    ),
    Transition.FINALIZE: TransitionRule(
        frozenset({DocumentStatus.ISSUED}),
        DocumentStatus.FINAL,
        TransitionPermission.EDIT_PROJECT,
    ),
    Transition.ARCHIVE: TransitionRule(
        frozenset(
            {
                DocumentStatus.DRAFT,
                DocumentStatus.IN_REVIEW,
                DocumentStatus.APPROVED,
                DocumentStatus.FINAL,
            }
        ),
        DocumentStatus.ARCHIVED,
        TransitionPermission.EDIT_PROJECT,
    ),
}


def allowed_transitions(status: DocumentStatus) -> frozenset[Transition]:
    return frozenset(
        transition for transition, rule in TRANSITIONS.items() if status in rule.sources
    )


def required_permission(transition: Transition) -> TransitionPermission:
    return TRANSITIONS[transition].permission


def is_web_link(text: str) -> bool:
    if _WHITESPACE.search(text):
        return False
    try:
        parts = urlsplit(text)
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.hostname)


def _name(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InvalidField("name", "es obligatorio")
    text = value.strip()
    if not is_storable(text):
        raise InvalidField("name", "contiene caracteres no permitidos")
    if len(text) > NAME_LIMIT:
        raise InvalidField("name", f"admite como máximo {NAME_LIMIT} caracteres")
    return text


def _link(value: Any) -> str:
    if not isinstance(value, str):
        raise InvalidField("folder_link", "es obligatorio")
    text = value.strip()
    if not text or not is_web_link(text):
        raise InvalidLink()
    return text


def _phase(value: Any) -> int:
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not PHASE_RANGE[0] <= value <= PHASE_RANGE[1]
    ):
        raise InvalidField("phase", f"debe estar entre {PHASE_RANGE[0]} y {PHASE_RANGE[1]}")
    return value


@dataclass(frozen=True)
class DeliverablePermissions:
    """What the person may do with this document; computed by the server, never by the client."""

    can_edit: bool
    actions: tuple[str, ...]


def permissions_for(
    deliverable: Deliverable,
    *,
    can_edit_project: bool,
    can_approve: bool,
    can_issue: bool,
) -> DeliverablePermissions:
    """Each transition needs its own permission; editing is impossible once issued or closed."""
    granted = {
        TransitionPermission.EDIT_PROJECT: can_edit_project,
        TransitionPermission.APPROVE_DOCUMENT: can_approve,
        TransitionPermission.ISSUE_DOCUMENT: can_issue,
    }
    actions = tuple(
        transition.value
        for transition in Transition
        if transition in allowed_transitions(deliverable.status)
        and granted[TRANSITIONS[transition].permission]
    )
    return DeliverablePermissions(
        can_edit=can_edit_project and deliverable.status not in LOCKED_STATUSES,
        actions=actions,
    )


@dataclass(frozen=True)
class Deliverable:
    id: str
    project_id: str
    name: str
    phase: int
    status: DocumentStatus
    version: int
    author: str
    reviewer: str | None
    approver: str | None
    signatory: str | None
    issued_at: datetime | None
    folder_link: str

    @classmethod
    def create(
        cls,
        *,
        project_id: str,
        name: Any,
        folder_link: Any,
        phase: Any,
        author: str,
    ) -> Deliverable:
        """A new document is version 1 in draft; the database assigns the id."""
        return cls(
            id="",
            project_id=project_id,
            name=_name(name),
            phase=_phase(phase),
            status=DocumentStatus.DRAFT,
            version=1,
            author=author,
            reviewer=None,
            approver=None,
            signatory=None,
            issued_at=None,
            folder_link=_link(folder_link),
        )

    def edit(self, *, name: Any = None, folder_link: Any = None) -> Deliverable:
        """Edit the working copy. Issued, final and archived documents are locked."""
        if self.status in LOCKED_STATUSES:
            raise DeliverableLocked(self.status)
        changes: dict[str, Any] = {}
        if name is not None:
            changes["name"] = _name(name)
        if folder_link is not None:
            changes["folder_link"] = _link(folder_link)
        if not changes:
            raise InvalidField("fields", "no hay cambios que guardar")
        return replace(self, **changes)

    def transition(self, transition: Transition, *, actor: str, at: datetime) -> Deliverable:
        """Move to the next documentary state, recording who did it and when."""
        rule = TRANSITIONS[transition]
        if self.status not in rule.sources:
            raise InvalidTransition(self.status, transition.value)
        changes: dict[str, Any] = {"status": rule.target}
        if transition is Transition.APPROVE:
            changes.update(reviewer=actor, approver=actor)
        elif transition is Transition.RETURN_TO_DRAFT:
            changes.update(reviewer=None, approver=None)
        elif transition is Transition.ISSUE:
            changes.update(signatory=actor, issued_at=at)
        elif transition is Transition.CORRECT:
            # Version n+1 opens with the issued data; the issued copy stays untouched.
            changes.update(
                version=self.version + 1,
                reviewer=None,
                approver=None,
                signatory=None,
                issued_at=None,
            )
        return replace(self, **changes)

    def changed_fields(self, update: Mapping[str, Any]) -> dict[str, Any]:
        """The values a caller asked to change, for the audit trail."""
        return {name: update[name] for name in ("name", "folder_link") if name in update}

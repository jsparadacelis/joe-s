"""Risks and issues of a project (RGB-39). Pure rules, no I/O, no AI.

A risk has not happened yet; an issue already has. Both live in one aggregate told apart by
`kind`. When a risk occurs it is closed and a new open issue, linked to it, carries its data.

proposed -> open (accept, a person with an owner) or dismissed (with a reason); open -> closed;
an open risk -> closed plus a new issue (occur). A proposal comes from a cross-data alert and
waits for a person: neither the system nor the AI ever accepts it.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date
from enum import Enum
from typing import Any

from backend.app.risks.domain.errors import (
    InvalidField,
    InvalidTransition,
    RiskLocked,
)
from backend.app.shared.text import is_storable

__all__ = [
    "AlertRef",
    "Impact",
    "Risk",
    "RiskKind",
    "RiskPermissions",
    "RiskStatus",
    "RiskTransition",
    "allowed_transitions",
    "optional_date",
    "parse_date",
    "permissions_for",
    "required_text",
]

TEXT_LIMIT = 2000
REASON_LIMIT = 1000
EDITABLE_FIELDS = ("description", "impact", "owner_id", "response", "review_on")
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")


class RiskKind(str, Enum):
    RISK = "risk"
    ISSUE = "issue"


class RiskStatus(str, Enum):
    PROPOSED = "proposed"
    OPEN = "open"
    CLOSED = "closed"
    DISMISSED = "dismissed"


class Impact(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class RiskTransition(str, Enum):
    ACCEPT = "accept"
    DISMISS = "dismiss"
    CLOSE = "close"
    OCCUR = "occur"


LOCKED_STATUSES = frozenset({RiskStatus.CLOSED, RiskStatus.DISMISSED})
# Open and closed items always have someone responsible; a proposal may wait for one.
OWNED_STATUSES = frozenset({RiskStatus.OPEN, RiskStatus.CLOSED})

# (kind, status) -> transitions it accepts. Anything missing accepts none.
_TRANSITIONS: dict[tuple[RiskKind, RiskStatus], frozenset[RiskTransition]] = {
    (RiskKind.RISK, RiskStatus.PROPOSED): frozenset(
        {RiskTransition.ACCEPT, RiskTransition.DISMISS}
    ),
    (RiskKind.RISK, RiskStatus.OPEN): frozenset({RiskTransition.CLOSE, RiskTransition.OCCUR}),
    (RiskKind.ISSUE, RiskStatus.OPEN): frozenset({RiskTransition.CLOSE}),
}

# The impact a proposal gets from the severity of its alert.
_IMPACT_BY_SEVERITY = {"warning": Impact.MEDIUM, "info": Impact.LOW}


@dataclass(frozen=True)
class AlertRef:
    """A cross-data alert in force, as this context needs it to propose a risk."""

    code: str
    severity: str
    message: str
    suggestion: str


@dataclass(frozen=True)
class RiskPermissions:
    """What the person may do with this item; computed by the server, never by the client."""

    can_edit: bool
    actions: tuple[str, ...]


def required_text(field: str, value: Any, limit: int) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InvalidField(field, "es obligatorio")
    text = value.strip()
    if not is_storable(text):
        raise InvalidField(field, "contiene caracteres no permitidos")
    if len(text) > limit:
        raise InvalidField(field, f"admite como máximo {limit} caracteres")
    return text


def _optional_text(field: str, value: Any, limit: int) -> str | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    return required_text(field, value, limit)


def parse_date(field: str, value: Any) -> date:
    """An ISO `YYYY-MM-DD` date (a `date` is accepted as is)."""
    if isinstance(value, date):
        return value
    if not isinstance(value, str) or not _ISO_DATE.fullmatch(value.strip()):
        raise InvalidField(field, "debe ser una fecha con formato AAAA-MM-DD")
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        raise InvalidField(field, "no es una fecha que exista") from None


def optional_date(field: str, value: Any) -> date | None:
    return None if value is None else parse_date(field, value)


def _enum(enum: type[Enum], field: str, value: Any) -> Any:
    try:
        return enum(value)
    except ValueError:
        options = ", ".join(member.value for member in enum)
        raise InvalidField(field, f"debe ser uno de: {options}") from None


def _owner(value: Any, *, required: bool) -> str | None:
    if value is None and not required:
        return None
    if not isinstance(value, str) or not value.strip():
        raise InvalidField("owner_id", "es obligatorio")
    return value.strip()


def allowed_transitions(risk: Risk) -> frozenset[RiskTransition]:
    return _TRANSITIONS.get((risk.kind, risk.status), frozenset())


def permissions_for(risk: Risk, *, can_edit_project: bool) -> RiskPermissions:
    """Only the team that edits the project acts; closed and dismissed items are read only."""
    if not can_edit_project:
        return RiskPermissions(can_edit=False, actions=())
    allowed = allowed_transitions(risk)
    return RiskPermissions(
        can_edit=risk.status not in LOCKED_STATUSES,
        actions=tuple(t.value for t in RiskTransition if t in allowed),
    )


@dataclass(frozen=True)
class Risk:
    id: str
    project_id: str
    kind: RiskKind
    status: RiskStatus
    description: str
    impact: Impact
    owner_id: str | None
    response: str | None
    review_on: date | None
    origin_alert: str | None
    dismissal_reason: str | None
    from_risk_id: str | None
    issue_id: str | None
    version: int

    @classmethod
    def create(
        cls,
        *,
        project_id: str,
        kind: Any,
        description: Any,
        impact: Any,
        owner_id: Any,
        response: Any,
        review_on: Any,
    ) -> Risk:
        """A risk or issue recorded by a person starts open, version 1; the database assigns
        the id."""
        return cls(
            id="",
            project_id=project_id,
            kind=_enum(RiskKind, "kind", kind),
            status=RiskStatus.OPEN,
            description=required_text("description", description, TEXT_LIMIT),
            impact=_enum(Impact, "impact", impact),
            owner_id=_owner(owner_id, required=True),
            response=_optional_text("response", response, TEXT_LIMIT),
            review_on=optional_date("review_on", review_on),
            origin_alert=None,
            dismissal_reason=None,
            from_risk_id=None,
            issue_id=None,
            version=1,
        )

    @classmethod
    def propose_from_alert(cls, project_id: str, alert: AlertRef) -> Risk:
        """A proposal without owner, waiting for a person to accept or dismiss it."""
        return cls(
            id="",
            project_id=project_id,
            kind=RiskKind.RISK,
            status=RiskStatus.PROPOSED,
            description=alert.message.strip()[:TEXT_LIMIT],
            impact=_IMPACT_BY_SEVERITY.get(alert.severity, Impact.LOW),
            owner_id=None,
            response=alert.suggestion.strip()[:TEXT_LIMIT] or None,
            review_on=None,
            origin_alert=alert.code,
            dismissal_reason=None,
            from_risk_id=None,
            issue_id=None,
            version=1,
        )

    def edit(self, changes: Mapping[str, Any]) -> Risk:
        """Change the given fields; `None` clears the response and the review date. Closed and
        dismissed items are locked."""
        if self.status in LOCKED_STATUSES:
            raise RiskLocked(self.status)
        if not isinstance(changes, Mapping) or not changes:
            raise InvalidField("fields", "no hay cambios que guardar")
        for name in changes:
            if name not in EDITABLE_FIELDS:
                raise InvalidField(str(name), "no existe o no se puede editar aquí")
        update: dict[str, Any] = {}
        if "description" in changes:
            update["description"] = required_text("description", changes["description"], TEXT_LIMIT)
        if "impact" in changes:
            update["impact"] = _enum(Impact, "impact", changes["impact"])
        if "owner_id" in changes:
            update["owner_id"] = _owner(changes["owner_id"], required=self.status in OWNED_STATUSES)
        if "response" in changes:
            update["response"] = _optional_text("response", changes["response"], TEXT_LIMIT)
        if "review_on" in changes:
            update["review_on"] = optional_date("review_on", changes["review_on"])
        return replace(self, **update, version=self.version + 1)

    def accept(self) -> Risk:
        """A person accepts a proposal: it opens, and someone has to own it."""
        self._check(RiskTransition.ACCEPT)
        if self.owner_id is None:
            raise InvalidField("owner_id", "asigna un propietario antes de aceptar el riesgo")
        return self._moved(RiskStatus.OPEN)

    def dismiss(self, reason: Any) -> Risk:
        self._check(RiskTransition.DISMISS)
        text = required_text("reason", reason, REASON_LIMIT)
        return replace(self._moved(RiskStatus.DISMISSED), dismissal_reason=text)

    def close(self) -> Risk:
        self._check(RiskTransition.CLOSE)
        return self._moved(RiskStatus.CLOSED)

    def occur(self) -> tuple[Risk, Risk]:
        """The risk happened: it closes and a new open issue, linked to it, keeps its data.
        The repository fills `issue_id` once the issue has its id."""
        self._check(RiskTransition.OCCUR)
        issue = replace(
            self,
            id="",
            kind=RiskKind.ISSUE,
            status=RiskStatus.OPEN,
            origin_alert=None,
            dismissal_reason=None,
            from_risk_id=self.id,
            issue_id=None,
            version=1,
        )
        return self._moved(RiskStatus.CLOSED), issue

    def _check(self, transition: RiskTransition) -> None:
        if transition not in allowed_transitions(self):
            raise InvalidTransition(self.status, transition.value)

    def _moved(self, status: RiskStatus) -> Risk:
        return replace(self, status=status, version=self.version + 1)

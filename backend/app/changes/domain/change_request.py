"""The change request of a project (RGB-38): what is to change and why, its impact, the options
studied, the recommendation, the promoter's decision and the documents it affects. Pure rules,
no I/O, no AI.

proposed -> analyzed -> approved or rejected; approved -> implemented. Decided changes
(approved, rejected, implemented) are locked. `version` counts state changes (1 on creation) and
is the one written to the audit trail.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date, datetime
from enum import Enum
from typing import Any

from backend.app.changes.domain.errors import (
    ChangeRequestLocked,
    InvalidField,
    InvalidTransition,
)
from backend.app.changes.domain.status import ChangeStatus, DecisionMedium, Transition
from backend.app.shared.links import is_web_link
from backend.app.shared.text import is_storable

__all__ = [
    "ChangeRequest",
    "ChangeRequestPermissions",
    "ChangeStatus",
    "DecisionMedium",
    "Impact",
    "ImpactArea",
    "Transition",
    "TransitionPermission",
    "allowed_transitions",
    "is_deliverable_id",
    "is_web_link",
    "permissions_for",
    "required_permission",
]

TEXT_LIMIT = 5000
OPTIONS_LIMIT = 20
DOCUMENTS_LIMIT = 20
DECISION_YEARS = (2000, 2100)
REQUIRED_TEXTS = ("origin", "cause", "description", "recommendation")
FORM_FIELDS = (
    "origin",
    "cause",
    "description",
    "impact",
    "options",
    "recommendation",
    "decision",
    "affected_documents",
)
IMPACT_AREAS = ("scope", "design", "regulation", "schedule", "documentation")
LOCKED_STATUSES = frozenset(
    {ChangeStatus.APPROVED, ChangeStatus.REJECTED, ChangeStatus.IMPLEMENTED}
)
_DELIVERABLE_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


class TransitionPermission(str, Enum):
    """Who performs the act, resolved by the central policy (`access.domain.policy`)."""

    EDIT_PROJECT = "edit_project"
    RECORD_CHANGE_DECISION = "record_change_decision"


@dataclass(frozen=True)
class TransitionRule:
    sources: frozenset[ChangeStatus]
    target: ChangeStatus
    permission: TransitionPermission


TRANSITIONS: dict[Transition, TransitionRule] = {
    Transition.ANALYZE: TransitionRule(
        frozenset({ChangeStatus.PROPOSED}),
        ChangeStatus.ANALYZED,
        TransitionPermission.EDIT_PROJECT,
    ),
    Transition.APPROVE: TransitionRule(
        frozenset({ChangeStatus.ANALYZED}),
        ChangeStatus.APPROVED,
        TransitionPermission.RECORD_CHANGE_DECISION,
    ),
    Transition.REJECT: TransitionRule(
        frozenset({ChangeStatus.ANALYZED}),
        ChangeStatus.REJECTED,
        TransitionPermission.RECORD_CHANGE_DECISION,
    ),
    Transition.IMPLEMENT: TransitionRule(
        frozenset({ChangeStatus.APPROVED}),
        ChangeStatus.IMPLEMENTED,
        TransitionPermission.EDIT_PROJECT,
    ),
}
_DECISIONS = frozenset({Transition.APPROVE, Transition.REJECT})


def allowed_transitions(status: ChangeStatus) -> frozenset[Transition]:
    return frozenset(
        transition for transition, rule in TRANSITIONS.items() if status in rule.sources
    )


def required_permission(transition: Transition) -> TransitionPermission:
    return TRANSITIONS[transition].permission


def is_deliverable_id(text: str) -> bool:
    """A deliverable id is a canonical (lowercase) UUID, as Postgres prints it."""
    return _DELIVERABLE_ID.fullmatch(text) is not None


@dataclass(frozen=True)
class ImpactArea:
    applies: bool
    description: str


@dataclass(frozen=True)
class Impact:
    """The five areas of the PRD; a marked area always carries its description."""

    scope: ImpactArea
    design: ImpactArea
    regulation: ImpactArea
    schedule: ImpactArea
    documentation: ImpactArea

    def as_dict(self) -> dict[str, dict[str, Any]]:
        return {
            area: {"applies": value.applies, "description": value.description}
            for area in IMPACT_AREAS
            for value in (getattr(self, area),)
        }


def _checked_text(field: str, text: str) -> str:
    if not is_storable(text):
        raise InvalidField(field, "contiene caracteres no permitidos")
    if len(text) > TEXT_LIMIT:
        raise InvalidField(field, f"admite como máximo {TEXT_LIMIT} caracteres")
    return text


def _required_text(field: str, value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InvalidField(field, "es obligatorio")
    return _checked_text(field, value.strip())


def _decision(value: Any) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise InvalidField("decision", "debe ser un texto")
    return _checked_text("decision", value.strip())


def _area(name: str, value: Any) -> ImpactArea:
    field = f"impact.{name}"
    if (
        not isinstance(value, Mapping)
        or set(value) != {"applies", "description"}
        or not isinstance(value["applies"], bool)
        or not isinstance(value["description"], str)
    ):
        raise InvalidField(field, "debe indicar si aplica y su descripción")
    if not value["applies"]:
        return ImpactArea(False, "")
    description = value["description"].strip()
    if not description:
        raise InvalidField(field, "la descripción es obligatoria si el área está marcada")
    return ImpactArea(True, _checked_text(field, description))


def _impact(value: Any) -> Impact:
    if not isinstance(value, Mapping) or set(value) != set(IMPACT_AREAS):
        raise InvalidField(
            "impact", "debe incluir alcance, diseño, normativa, plazo y documentación"
        )
    return Impact(**{name: _area(name, value[name]) for name in IMPACT_AREAS})


def _text_list(field: str, value: Any) -> tuple[str, ...]:
    """A list of texts, trimmed and without blank entries."""
    if not isinstance(value, (list, tuple)) or not all(isinstance(item, str) for item in value):
        raise InvalidField(field, "debe ser una lista de textos")
    return tuple(_checked_text(field, item.strip()) for item in value if item.strip())


def _options(value: Any) -> tuple[str, ...]:
    options = _text_list("options", value)
    if len(options) > OPTIONS_LIMIT:
        raise InvalidField("options", f"admite como máximo {OPTIONS_LIMIT} opciones")
    return options


def _documents(value: Any) -> tuple[str, ...]:
    documents = _text_list("affected_documents", value)
    if len(documents) > DOCUMENTS_LIMIT:
        raise InvalidField("affected_documents", f"admite como máximo {DOCUMENTS_LIMIT} documentos")
    for document in documents:
        if not (is_web_link(document) or is_deliverable_id(document)):
            raise InvalidField(
                "affected_documents",
                "cada documento debe ser un enlace http:// o https:// o un entregable del proyecto",
            )
    return documents


_PARSERS = {
    "origin": lambda value: _required_text("origin", value),
    "cause": lambda value: _required_text("cause", value),
    "description": lambda value: _required_text("description", value),
    "recommendation": lambda value: _required_text("recommendation", value),
    "impact": _impact,
    "options": _options,
    "decision": _decision,
    "affected_documents": _documents,
}
# Optional lists start empty; the required texts and the impact have no default.
_DEFAULTS: dict[str, Any] = {"options": [], "affected_documents": []}


def _decision_date(value: Any) -> date:
    if value is None:
        raise InvalidField("decision_date", "es obligatoria para aprobar o rechazar")
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, str):
        if _ISO_DATE.fullmatch(value) is None:
            raise InvalidField("decision_date", "debe tener el formato AAAA-MM-DD")
        try:
            value = date.fromisoformat(value)
        except ValueError as error:
            raise InvalidField("decision_date", "no es una fecha real") from error
    if not isinstance(value, date):
        raise InvalidField("decision_date", "debe tener el formato AAAA-MM-DD")
    if not DECISION_YEARS[0] <= value.year <= DECISION_YEARS[1]:
        raise InvalidField(
            "decision_date", f"debe estar entre {DECISION_YEARS[0]} y {DECISION_YEARS[1]}"
        )
    return value


def _decision_medium(value: Any) -> DecisionMedium:
    if value is None:
        raise InvalidField("decision_medium", "es obligatorio para aprobar o rechazar")
    try:
        return DecisionMedium(value)
    except ValueError as error:
        raise InvalidField("decision_medium", "debe ser correo, reunión, firma u otro") from error


@dataclass(frozen=True)
class ChangeRequestPermissions:
    """What the person may do with this change; computed by the server, never by the client."""

    can_edit: bool
    actions: tuple[str, ...]


def permissions_for(
    change: ChangeRequest, *, can_edit_project: bool, can_record_decision: bool
) -> ChangeRequestPermissions:
    """Each transition needs its own permission; a decided change is never edited."""
    granted = {
        TransitionPermission.EDIT_PROJECT: can_edit_project,
        TransitionPermission.RECORD_CHANGE_DECISION: can_record_decision,
    }
    actions = tuple(
        transition.value
        for transition in Transition
        if transition in allowed_transitions(change.status)
        and granted[TRANSITIONS[transition].permission]
    )
    return ChangeRequestPermissions(
        can_edit=can_edit_project and change.status not in LOCKED_STATUSES,
        actions=actions,
    )


@dataclass(frozen=True)
class ChangeRequest:
    id: str
    project_id: str
    origin: str
    cause: str
    description: str
    impact: Impact
    options: tuple[str, ...]
    recommendation: str
    decision: str
    affected_documents: tuple[str, ...]
    status: ChangeStatus
    version: int
    decision_date: date | None
    decision_medium: DecisionMedium | None
    decided_by: str | None

    @classmethod
    def create(cls, *, project_id: str, data: Any) -> ChangeRequest:
        """A new change is a version 1 proposal; the database assigns the id."""
        if not isinstance(data, Mapping):
            raise InvalidField("fields", "debe ser un objeto con los datos del cambio")
        form = {name: _PARSERS[name](data.get(name, _DEFAULTS.get(name))) for name in FORM_FIELDS}
        return cls(
            id="",
            project_id=project_id,
            **form,
            status=ChangeStatus.PROPOSED,
            version=1,
            decision_date=None,
            decision_medium=None,
            decided_by=None,
        )

    def edit(self, /, **fields: Any) -> ChangeRequest:
        """Edit the form. Approved, rejected and implemented changes are locked."""
        if self.status in LOCKED_STATUSES:
            raise ChangeRequestLocked(self.status)
        if not fields:
            raise InvalidField("fields", "no hay cambios que guardar")
        for name in fields:
            if name not in FORM_FIELDS:
                raise InvalidField(name, "no existe o no se puede editar aquí")
        return replace(self, **{name: _PARSERS[name](value) for name, value in fields.items()})

    def transition(
        self,
        transition: Transition,
        *,
        actor: str,
        decision_date: Any = None,
        decision_medium: Any = None,
    ) -> ChangeRequest:
        """Move to the next state. Approving and rejecting record when, how and who."""
        rule = TRANSITIONS[transition]
        if self.status not in rule.sources:
            raise InvalidTransition(self.status, transition.value)
        changes: dict[str, Any] = {"status": rule.target, "version": self.version + 1}
        if transition in _DECISIONS:
            changes.update(
                decision_date=_decision_date(decision_date),
                decision_medium=_decision_medium(decision_medium),
                decided_by=actor,
            )
        return replace(self, **changes)

    def form(self) -> dict[str, Any]:
        """The form fields as plain JSON values, for the audit trail and the API."""
        return {name: self.form_value(name) for name in FORM_FIELDS}

    def form_value(self, name: str) -> Any:
        value = getattr(self, name)
        if isinstance(value, Impact):
            return value.as_dict()
        if isinstance(value, tuple):
            return list(value)
        return value

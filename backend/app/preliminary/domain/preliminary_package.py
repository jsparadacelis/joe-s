"""The preliminary package, exit deliverable of phase 3 · Anteproyecto (RGB-35): fields,
validation, completeness and permissions. Pure rules, no I/O. The team writes it; nothing here
is produced by AI."""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any
from urllib.parse import urlsplit

from backend.app.preliminary.domain.errors import (
    PACKAGE_FIELD_LABELS,
    InvalidPackageField,
    InvalidPackageRequest,
    UnknownPackageField,
)
from backend.app.shared.text import is_storable

PRELIMINARY_PHASE = 3  # the package is the exit deliverable of phase 3, editable only there
PRELIMINARY_PACKAGE_KEY = "preliminary_package"  # key of the exit deliverable content
FROZEN_PACKAGE_VERSION = 1  # frozen once, when promoting from phase 3

EDITABLE_FIELDS = ("alternatives", "target_cost", "materiality_links", "client_approval")
REQUIRED_FIELDS = EDITABLE_FIELDS

_ITEMS_MAX = 20
_ALTERNATIVE_LIMIT = 500
_LINK_LIMIT = 2000
_COST_MAX = 1_000_000_000
_COST_DECIMALS = 2
_APPROVAL_YEARS = (2000, 2100)
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
_WHITESPACE = re.compile(r"\s")


def _list(field: str, value: Any, limit: int) -> list[str]:
    """A list of texts: trimmed, blank ones dropped, then counted and measured."""
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise InvalidPackageField(field, "debe ser una lista de textos")
    items = [item.strip() for item in value if item.strip()]
    if len(items) > _ITEMS_MAX:
        raise InvalidPackageField(field, f"admite como máximo {_ITEMS_MAX} elementos")
    for item in items:
        if not is_storable(item):
            raise InvalidPackageField(field, "contiene caracteres no permitidos")
        if len(item) > limit:
            raise InvalidPackageField(field, f"cada elemento admite como máximo {limit} caracteres")
    return items


def _is_web_link(text: str) -> bool:
    if _WHITESPACE.search(text):
        return False
    try:
        parts = urlsplit(text)
    except ValueError:
        return False
    return parts.scheme in ("http", "https") and bool(parts.hostname)


def _links(value: Any) -> list[str]:
    field = "materiality_links"
    links = _list(field, value, _LINK_LIMIT)
    for link in links:
        if not _is_web_link(link):
            raise InvalidPackageField(
                field, "cada enlace debe empezar por http:// o https:// e incluir el dominio"
            )
    return links


def _cost(value: Any) -> int | float | None:
    if value is None:
        return None
    reason = (
        "debe ser un número en euros, mayor que 0, de hasta 1.000.000.000 y con "
        f"como máximo {_COST_DECIMALS} decimales"
    )
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InvalidPackageField("target_cost", reason)
    if isinstance(value, float) and not math.isfinite(value):
        raise InvalidPackageField("target_cost", reason)
    if not 0 < value <= _COST_MAX:
        raise InvalidPackageField("target_cost", reason)
    exact = Decimal(repr(value))
    if exact.as_tuple().exponent < -_COST_DECIMALS:  # type: ignore[operator]
        raise InvalidPackageField("target_cost", reason)
    return int(exact) if exact == exact.to_integral_value() else float(value)


def _approval_date(value: Any) -> str:
    reason = "la fecha debe tener el formato AAAA-MM-DD y ser real (entre 2000 y 2100)"
    if not isinstance(value, str):
        raise InvalidPackageField("client_approval", reason)
    text = value.strip()
    try:
        if not _ISO_DATE.fullmatch(text):
            raise ValueError(text)
        parsed = date.fromisoformat(text)
    except ValueError:
        raise InvalidPackageField("client_approval", reason) from None
    if not _APPROVAL_YEARS[0] <= parsed.year <= _APPROVAL_YEARS[1]:
        raise InvalidPackageField("client_approval", reason)
    return text


def _approval(value: Any) -> dict[str, str] | None:
    """`None` clears it; otherwise only {"date": "YYYY-MM-DD"}. Who registers it is set by the
    application from the request, never accepted from the client."""
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {"date"}:
        raise InvalidPackageField("client_approval", 'debe ser un objeto con solo la clave "date"')
    return {"date": _approval_date(value["date"])}


def validate_package_update(fields: Any) -> dict[str, Any]:
    """Unknown keys first, then values. `None` (or an empty list) means "clear it"."""
    if not isinstance(fields, dict) or not fields:
        raise InvalidPackageRequest()
    for name in fields:
        if name not in EDITABLE_FIELDS:
            raise UnknownPackageField(name)
    checks = {
        "alternatives": lambda v: _list("alternatives", v, _ALTERNATIVE_LIMIT),
        "target_cost": _cost,
        "materiality_links": _links,
        "client_approval": _approval,
    }
    return {name: checks[name](value) for name, value in fields.items()}


def _stored_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str) and item.strip()]


def _stored_approval(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, Mapping) or not value.get("date"):
        return None
    return {"date": value["date"], "registered_by": value.get("registered_by")}


def build_package(stored: Mapping[str, Any] | None) -> dict[str, Any]:
    """Every editable field, in display order: empty lists, no cost and no approval when
    nothing is stored."""
    stored = stored or {}
    cost = stored.get("target_cost")
    if isinstance(cost, bool) or not isinstance(cost, (int, float)):
        cost = None
    return {
        "alternatives": _stored_list(stored.get("alternatives")),
        "target_cost": cost,
        "materiality_links": _stored_list(stored.get("materiality_links")),
        "client_approval": _stored_approval(stored.get("client_approval")),
    }


@dataclass(frozen=True)
class Completeness:
    missing: list[str]
    alternatives_studied: bool
    target_cost_set: bool
    materiality_links_added: bool
    client_approval_recorded: bool

    @property
    def complete(self) -> bool:
        return not self.missing


def completeness(package: Mapping[str, Any]) -> Completeness:
    found = {
        "alternatives": bool(package["alternatives"]),
        "target_cost": package["target_cost"] is not None and package["target_cost"] > 0,
        "materiality_links": bool(package["materiality_links"]),
        "client_approval": package["client_approval"] is not None,
    }
    return Completeness(
        missing=[PACKAGE_FIELD_LABELS[name] for name in REQUIRED_FIELDS if not found[name]],
        alternatives_studied=found["alternatives"],
        target_cost_set=found["target_cost"],
        materiality_links_added=found["materiality_links"],
        client_approval_recorded=found["client_approval"],
    )


@dataclass(frozen=True)
class PackagePermissions:
    """What the person may do with the package; computed by the server, never by the client."""

    can_edit: bool
    can_promote: bool


def package_permissions(
    *, phase: int, editor: bool, promoter: bool, completeness: Completeness
) -> PackagePermissions:
    """Edit: phase 3 and edition of the project. Promote: phase 3, the phase's promotion
    authority and nothing left to complete."""
    in_phase = phase == PRELIMINARY_PHASE
    return PackagePermissions(
        can_edit=in_phase and editor,
        can_promote=in_phase and promoter and completeness.complete,
    )


@dataclass(frozen=True)
class ProjectPackage:
    """The package as a person sees it: the live draft in phase 3, the frozen version after."""

    code: str
    phase: int
    frozen_version: int | None
    fields: dict[str, Any]
    completeness: Completeness
    permissions: PackagePermissions

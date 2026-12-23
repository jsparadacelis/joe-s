"""The words of the project sheet PDF: Spanish labels and values, ready to draw.

The labels are those of the screen (the project sheet of the front), so the paper and the
screen say the same.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

from backend.app.lifecycle.domain.phases import PHASES
from backend.app.opportunity.domain.project_sheet import ProjectSheet, SheetField

TITLE = "Ficha de proyecto"
EMPTY = "Sin rellenar"

_BLOCK_LABELS = {
    "identification": "Identificación",
    "engagement": "Encargo",
    "governance": "Gobierno",
    "client_contact": "Cliente",
    "timing": "Tiempo",
    "risk": "Riesgo",
    "information": "Información",
    "status": "Estado",
}

_FIELD_LABELS = {
    "code": "Código",
    "name": "Nombre",
    "client": "Cliente",
    "location": "Ubicación",
    "cadastral_reference": "Referencia catastral",
    "project_type": "Tipología",
    "scale": "Escala",
    "scope_included": "Alcance incluido",
    "scope_excluded": "Alcance excluido",
    "contract_signed_on": "Fecha de firma del contrato",
    "sponsor": "Promotor",
    "project_director": "Dirección del proyecto",
    "technical_lead": "Responsable técnico",
    "team": "Equipo",
    "external_collaborators": "Colaboradores externos",
    "contact": "Contacto del cliente",
    "confirmed_plan": "Plan confirmado",
    "next_milestone": "Próximo hito",
    "next_milestone_on": "Fecha del próximo hito",
    "main_risk": "Riesgo principal",
    "risk_owner": "Responsable del riesgo",
    "repository_path": "Ruta del repositorio",
    "traffic_light": "Semáforo",
}

_VALUE_LABELS = {
    "project_type": {
        "single_family_house": "Vivienda unifamiliar",
        "rehabilitation": "Rehabilitación",
        "multi_family": "Plurifamiliar",
        "facility": "Dotacional",
        "industrial": "Industrial",
        "renovation_interiors": "Reforma de interiores",
    },
    "scale": {"small": "Pequeña", "medium": "Media", "large": "Grande"},
    "traffic_light": {"green": "En plazo", "amber": "Atención", "red": "Plan superado"},
}

_DATE_FIELDS = frozenset({"contract_signed_on", "next_milestone_on"})
_PHASE_NAMES = {phase.id: phase.name for phase in PHASES}


@dataclass(frozen=True)
class DocumentBlock:
    title: str
    fields: tuple[tuple[str, str], ...]  # (label, text)


@dataclass(frozen=True)
class SheetDocument:
    title: str
    code: str
    project_name: str
    version: str
    phase: str
    exported_on: str
    completion: str
    blocks: tuple[DocumentBlock, ...]


def _weeks(count: int) -> str:
    return f"{count} {'semana' if count == 1 else 'semanas'}"


def _plan_text(plan: dict[str, Any]) -> str:
    lines = [f"{_weeks(plan['total'])} en total"]
    for phase, weeks in sorted(plan["weeks_by_phase"].items(), key=lambda item: int(item[0])):
        lines.append(f"Fase {phase} · {_PHASE_NAMES.get(int(phase), '')}: {_weeks(weeks)}")
    return "\n".join(lines)


def _day(value: str) -> str:
    try:
        return date.fromisoformat(value).strftime("%d/%m/%Y")
    except ValueError:
        return value


def _value_text(field: SheetField) -> str:
    value = field.value
    if value is None:
        return EMPTY
    if isinstance(value, dict):
        return _plan_text(value)
    if field.field in _DATE_FIELDS:
        return _day(value)
    return _VALUE_LABELS.get(field.field, {}).get(value, str(value))


def _field_value(sheet: ProjectSheet, name: str) -> str | None:
    for block in sheet.blocks:
        for field in block.fields:
            if field.field == name and isinstance(field.value, str):
                return field.value
    return None


def build_document(sheet: ProjectSheet, exported_at: datetime) -> SheetDocument:
    version = (
        "En curso"
        if sheet.frozen_version is None
        else f"Congelada (versión {sheet.frozen_version})"
    )
    completion = sheet.completion
    return SheetDocument(
        title=TITLE,
        code=sheet.code,
        project_name=_field_value(sheet, "name") or "",
        version=version,
        phase=f"Fase {sheet.phase} · {_PHASE_NAMES.get(sheet.phase, '')}",
        exported_on=exported_at.strftime("%d/%m/%Y %H:%M"),
        completion=(
            f"{completion.percent} % completada "
            f"({completion.filled} de {completion.required} campos obligatorios)"
        ),
        blocks=tuple(
            DocumentBlock(
                _BLOCK_LABELS.get(block.block, block.block),
                tuple(
                    (_FIELD_LABELS.get(field.field, field.field), _value_text(field))
                    for field in block.fields
                ),
            )
            for block in sheet.blocks
        ),
    )

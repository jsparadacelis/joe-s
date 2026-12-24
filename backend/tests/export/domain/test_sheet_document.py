"""The text of the project sheet PDF (RGB-44): Spanish labels and values, no layout."""

from datetime import datetime, timedelta, timezone

from backend.app.export.domain.sheet_document import build_document
from backend.app.opportunity.domain.project_sheet import (
    Completion,
    ProjectSheet,
    SheetBlock,
    SheetField,
)

EXPORTED_AT = datetime(2026, 12, 23, 14, 5, tzinfo=timezone(timedelta(hours=1)))


def a_sheet(frozen_version=None, phase=1, fields=None):
    fields = fields or (
        SheetField("code", True, "PRY-2026-001", "auto"),
        SheetField("name", True, "Casa Ñandú (sample)", "scoring"),
        SheetField("project_type", True, "single_family_house", "scoring"),
        SheetField("scale", True, "medium", "scoring"),
        SheetField("cadastral_reference", True, None, "manual"),
    )
    return ProjectSheet(
        "PRY-2026-001",
        phase,
        Completion(4, 5, 80),
        (SheetBlock("identification", 4, 5, False, fields),),
        frozen_version=frozen_version,
    )


def values(document, block=0):
    return dict(document.blocks[block].fields)


def test_the_header_has_the_code_the_live_version_and_the_date_of_the_export():
    document = build_document(a_sheet(), EXPORTED_AT)

    assert document.title == "Ficha de proyecto"
    assert document.code == "PRY-2026-001"
    assert document.project_name == "Casa Ñandú (sample)"
    assert document.version == "En curso"
    assert document.exported_on == "23/12/2026 14:05"


def test_a_frozen_sheet_says_it_is_frozen_with_its_version():
    document = build_document(a_sheet(frozen_version=1, phase=4), EXPORTED_AT)

    assert document.version == "Congelada (versión 1)"
    assert document.phase == "Fase 4 · Proyecto básico"


def test_completion_is_shown_in_words():
    assert build_document(a_sheet(), EXPORTED_AT).completion == (
        "80 % completada (4 de 5 campos obligatorios)"
    )


def test_blocks_and_fields_have_spanish_labels_and_enum_values_are_translated():
    document = build_document(a_sheet(), EXPORTED_AT)

    assert document.blocks[0].title == "Identificación"
    assert values(document) == {
        "Código": "PRY-2026-001",
        "Nombre": "Casa Ñandú (sample)",
        "Tipología": "Vivienda unifamiliar",
        "Escala": "Media",
        "Referencia catastral": "Sin rellenar",
    }


def test_dates_are_day_month_year_and_the_traffic_light_is_a_word():
    fields = (
        SheetField("contract_signed_on", True, "2026-02-03", "manual"),
        SheetField("traffic_light", False, "amber", "auto"),
    )

    document = build_document(a_sheet(fields=fields), EXPORTED_AT)

    assert values(document) == {"Fecha de firma del contrato": "03/02/2026", "Semáforo": "Atención"}


def test_the_confirmed_plan_lists_the_weeks_of_each_phase():
    plan = {"weeks_by_phase": {"1": 2, "2": 3, "3": 1}, "total": 6}

    document = build_document(
        a_sheet(fields=(SheetField("confirmed_plan", True, plan, "scoring"),)), EXPORTED_AT
    )

    assert values(document)["Plan confirmado"] == (
        "6 semanas en total\nFase 1 · Inicio: 2 semanas\n"
        "Fase 2 · Briefing y concepto: 3 semanas\nFase 3 · Anteproyecto: 1 semana"
    )


def test_a_long_text_keeps_its_line_breaks():
    text = "Primera línea.\nSegunda línea con € y m²."

    document = build_document(
        a_sheet(fields=(SheetField("scope_included", True, text, "manual"),)), EXPORTED_AT
    )

    assert values(document)["Alcance incluido"] == text


def test_a_date_that_is_not_iso_is_shown_as_it_is():
    document = build_document(
        a_sheet(fields=(SheetField("contract_signed_on", True, "pronto", "manual"),)), EXPORTED_AT
    )

    assert values(document) == {"Fecha de firma del contrato": "pronto"}

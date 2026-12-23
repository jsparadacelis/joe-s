"""FpdfSheetRenderer (RGB-44): the sheet as a PDF with a font that covers Spanish."""

import io
import re
from datetime import datetime, timedelta, timezone

import pytest
from pypdf import PdfReader

from backend.app.export.infrastructure.pdf_sheet import FpdfSheetRenderer
from backend.app.opportunity.domain.project_sheet import (
    Completion,
    ProjectSheet,
    SheetBlock,
    SheetField,
)

EXPORTED_AT = datetime(2026, 12, 23, 14, 5, tzinfo=timezone(timedelta(hours=1)))
LONG_SENTENCE = "El alcance incluye la redacción completa del proyecto de ejecución. "


def a_sheet(extra_fields=(), frozen_version=None, phase=1):
    fields = (
        SheetField("code", True, "PRY-2026-001", "auto"),
        SheetField("name", True, "Casa Ñandú año 1 (sample)", "scoring"),
        SheetField("client", True, "Cliente de ejemplo S.L. (sample)", "scoring"),
        SheetField("location", True, "Calle Mayor, 1 · Cádiz (sample)", "scoring"),
        SheetField("project_type", True, "single_family_house", "scoring"),
        SheetField("scale", True, "medium", "scoring"),
        SheetField("cadastral_reference", True, None, "manual"),
        *extra_fields,
    )
    return ProjectSheet(
        "PRY-2026-001",
        phase,
        Completion(6, 7, 86),
        (SheetBlock("identification", 6, 7, False, fields),),
        frozen_version=frozen_version,
    )


def render(sheet=None):
    return FpdfSheetRenderer().render(sheet or a_sheet(), EXPORTED_AT)


def pages_text(pdf: bytes) -> list[str]:
    return [page.extract_text() for page in PdfReader(io.BytesIO(pdf)).pages]


def full_text(pdf: bytes) -> str:
    return "\n".join(pages_text(pdf))


def test_it_is_a_pdf():
    pdf = render()

    assert pdf.startswith(b"%PDF-")
    assert len(PdfReader(io.BytesIO(pdf)).pages) == 1


def test_it_says_in_spanish_what_it_is_which_project_which_version_and_when():
    text = full_text(render())

    for expected in (
        "Ficha de proyecto",
        "PRY-2026-001",
        "Versión: En curso",
        "Exportada el 23/12/2026 14:05",
        "Fase 1 · Inicio",
        "86 % completada (6 de 7 campos obligatorios)",
    ):
        assert expected in text


def test_a_frozen_sheet_says_so():
    text = full_text(render(a_sheet(frozen_version=1, phase=4)))

    assert "Versión: Congelada (versión 1)" in text
    assert "Fase 4 · Proyecto básico" in text


def test_accents_enye_euro_and_square_metres_survive_in_the_text_layer():
    extra = (
        SheetField(
            "scope_included", True, "Superficie 120 m² · presupuesto 250.000 € · ¿viable?", "manual"
        ),
    )

    text = full_text(render(a_sheet(extra)))

    for expected in (
        "Identificación",
        "Ñandú año",
        "Cádiz",
        "Ubicación",
        "Tipología",
        "120 m²",
        "250.000 €",
        "¿viable?",
    ):
        assert expected in text


def test_labels_and_values_are_printed_and_the_empty_ones_say_so():
    text = full_text(render())

    assert "Vivienda unifamiliar" in text
    assert "Media" in text
    assert "Referencia catastral" in text
    assert "Sin rellenar" in text


def test_a_long_text_with_line_breaks_flows_onto_more_pages_and_nothing_is_cut():
    paragraphs = [f"Párrafo {n}. " + LONG_SENTENCE * 12 for n in range(1, 30)]
    extra = (SheetField("scope_included", True, "\n".join(paragraphs), "manual"),)

    pdf = render(a_sheet(extra))
    pages = pages_text(pdf)
    body = [re.sub(r"Página \d+ de \d+", "", page) for page in pages]  # the footer of each page
    text = " ".join(" ".join(body).split())

    assert len(pages) > 1
    for n in (1, 15, 29):
        assert f"Párrafo {n}." in text
    assert text.count("redacción completa del proyecto de ejecución") == 29 * 12


def test_a_word_longer_than_the_line_does_not_overflow_the_page():
    token = "X" * 400
    extra = (SheetField("scope_included", True, token, "manual"),)
    pdf = render(a_sheet(extra))
    reader = PdfReader(io.BytesIO(pdf))
    width = float(reader.pages[0].mediabox.width)
    seen = []

    def visit(text, current_matrix, text_matrix, font_dict, font_size):
        if text.strip():
            seen.append((text_matrix[4], len(text) * font_size * 0.5))

    for page in reader.pages:
        page.extract_text(visitor_text=visit)

    assert seen
    assert max(x for x, _ in seen) < width
    assert "".join(full_text(pdf).split()).count("X") == 400


def test_every_page_has_its_number_and_the_total():
    paragraphs = [LONG_SENTENCE * 20 for _ in range(30)]
    extra = (SheetField("scope_included", True, "\n".join(paragraphs), "manual"),)

    pages = pages_text(render(a_sheet(extra)))

    total = len(pages)
    assert total > 1
    for number, text in enumerate(pages, start=1):
        assert f"Página {number} de {total}" in text


def test_the_font_is_embedded_not_assumed_on_the_reader_machine():
    assert b"DejaVuSans" in render()


def test_the_same_sheet_gives_the_same_file():
    assert render() == render()


def test_the_code_is_in_the_document_title_metadata():
    metadata = PdfReader(io.BytesIO(render())).metadata

    assert "PRY-2026-001" in metadata.title


@pytest.mark.parametrize("value", ["=1+1", "-5 m²", "@usuario"])
def test_text_that_looks_like_a_formula_is_just_text_in_a_pdf(value):
    extra = (SheetField("scope_included", True, value, "manual"),)

    assert value in full_text(render(a_sheet(extra)))

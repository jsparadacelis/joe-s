"""Draws the project sheet as a PDF with fpdf2 (pure Python, no system libraries).

The DejaVu Sans fonts live next to this module and are embedded in the file: they cover Spanish
accents, ñ, ¿ ¡, € and m². Long text wraps (even a word longer than the line) and flows onto
new pages.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from fpdf import FPDF

from backend.app.export.domain.sheet_document import SheetDocument, build_document
from backend.app.opportunity.domain.project_sheet import ProjectSheet

FONTS = Path(__file__).parent / "fonts"
FAMILY = "DejaVuSans"
_MARGIN = 18
_GREY = (90, 90, 90)


class _SheetPdf(FPDF):
    def __init__(self) -> None:
        super().__init__(format="A4")
        self.add_font(FAMILY, "", str(FONTS / "DejaVuSans.ttf"))
        self.add_font(FAMILY, "B", str(FONTS / "DejaVuSans-Bold.ttf"))
        self.set_margins(_MARGIN, _MARGIN, _MARGIN)
        self.set_auto_page_break(auto=True, margin=_MARGIN + 4)
        self.alias_nb_pages()

    def footer(self) -> None:
        self.set_y(-_MARGIN)
        self.set_font(FAMILY, "", 8)
        self.set_text_color(*_GREY)
        self.cell(0, 6, f"Página {self.page_no()} de {{nb}}", align="C")


def _line(pdf: _SheetPdf, text: str, *, size: int, bold: bool = False, gap: float = 0) -> None:
    pdf.set_font(FAMILY, "B" if bold else "", size)
    pdf.multi_cell(0, size * 0.55 + 2, text, align="L", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(gap)


class FpdfSheetRenderer:
    def render(self, sheet: ProjectSheet, exported_at: datetime) -> bytes:
        document = build_document(sheet, exported_at)
        pdf = _SheetPdf()
        pdf.set_title(f"{document.title} {document.code}")
        pdf.set_creator("RGB Proyectos")
        pdf.set_creation_date(exported_at)
        pdf.add_page()
        self._header(pdf, document)
        for block in document.blocks:
            self._block(pdf, block)
        return bytes(pdf.output())

    def _header(self, pdf: _SheetPdf, document: SheetDocument) -> None:
        pdf.set_text_color(0, 0, 0)
        _line(pdf, document.title, size=18, bold=True)
        _line(pdf, f"{document.code} · {document.project_name}".rstrip(" ·"), size=12, bold=True)
        pdf.set_text_color(*_GREY)
        _line(pdf, f"Versión: {document.version}", size=9)
        _line(pdf, document.phase, size=9)
        _line(pdf, document.completion, size=9)
        _line(pdf, f"Exportada el {document.exported_on}", size=9, gap=4)

    def _block(self, pdf: _SheetPdf, block) -> None:
        pdf.set_text_color(0, 0, 0)
        pdf.ln(3)
        _line(pdf, block.title, size=13, bold=True, gap=1)
        for label, text in block.fields:
            pdf.set_text_color(*_GREY)
            _line(pdf, label, size=8, bold=True)
            pdf.set_text_color(0, 0, 0)
            _line(pdf, text, size=10, gap=2)

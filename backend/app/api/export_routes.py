"""Export routes (RGB-44): the whole study as JSON or a zip of CSVs, and a project sheet as PDF.

Only a partner or a director may call them; the use cases decide, audit the refusal and the
success, and `NotPermitted` becomes a 403 in `main`. Files are never cached.
"""

from __future__ import annotations

import re
import tempfile
from collections.abc import Callable, Iterator
from typing import Annotated, BinaryIO

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response, StreamingResponse

from backend.app.api.dependencies import (
    ExportProjectSheetBuilder,
    ExportStudyBuilder,
    export_project_sheet_builder,
    export_study_builder,
    request_context,
)
from backend.app.export.application.export_study import ExportFormat, StudyExport
from backend.app.export.application.formats import write_json, write_zip
from backend.app.opportunity.domain.errors import ProjectNotFound, SheetNotFound
from backend.app.study.domain.context import RequestContext

router = APIRouter(tags=["export"])

Context = Annotated[RequestContext, Depends(request_context)]
StudyBuilder = Annotated[ExportStudyBuilder, Depends(export_study_builder)]
SheetBuilder = Annotated[ExportProjectSheetBuilder, Depends(export_project_sheet_builder)]

SPOOL_IN_MEMORY_BYTES = 8 * 1024 * 1024  # beyond this the rendered file spills to disk
CHUNK = 64 * 1024


def _headers(file_name: str) -> dict[str, str]:
    return {
        "Content-Disposition": f'attachment; filename="{file_name}"',
        "Cache-Control": "no-store",
    }


def _safe(text: str) -> str:
    """A file name part in plain ASCII: anything else becomes an underscore."""
    return re.sub(r"[^A-Za-z0-9._-]", "_", text)


def _chunks(file: BinaryIO) -> Iterator[bytes]:
    try:
        while chunk := file.read(CHUNK):
            yield chunk
    finally:
        file.close()


def _download(
    export: StudyExport, write: Callable[[StudyExport, BinaryIO], None], kind: str, extension: str
) -> StreamingResponse:
    """The file is rendered completely before answering, so a failure is a clean 500 and the
    size is known; it stays in memory up to 8 MB and spills to disk beyond that."""
    spool = tempfile.SpooledTemporaryFile(max_size=SPOOL_IN_MEMORY_BYTES)  # noqa: SIM115
    try:
        write(export, spool)
        size = spool.tell()
        spool.seek(0)
    except BaseException:
        spool.close()
        raise
    day = export.exported_at.date().isoformat()
    headers = {**_headers(f"rgb-study-{day}.{extension}"), "Content-Length": str(size)}
    return StreamingResponse(_chunks(spool), media_type=kind, headers=headers)


@router.get("/api/export/study.json")
def export_json(context: Context, build: StudyBuilder) -> StreamingResponse:
    export = build(context).execute(context, ExportFormat.JSON)
    return _download(export, write_json, "application/json", "json")


@router.get("/api/export/study.zip")
def export_zip(context: Context, build: StudyBuilder) -> StreamingResponse:
    export = build(context).execute(context, ExportFormat.ZIP)
    return _download(export, write_zip, "application/zip", "zip")


@router.get("/api/projects/{code}/sheet.pdf")
def export_sheet_pdf(code: str, context: Context, build: SheetBuilder) -> Response:
    try:
        sheet = build(context).execute(context, code)
    except ProjectNotFound as error:
        raise _not_found(error.code, str(error)) from error
    except SheetNotFound as error:
        raise _not_found(error.code, error.message) from error
    return Response(
        sheet.content,
        media_type="application/pdf",
        headers=_headers(f"rgb-sheet-{_safe(sheet.code)}.pdf"),
    )


def _not_found(code: str, message: str) -> HTTPException:
    return HTTPException(404, detail={"code": code, "message": message})

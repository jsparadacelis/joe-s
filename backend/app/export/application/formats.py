"""The two output formats of the study export: one JSON document and a zip of CSV files.

Both write to a file object one entity at a time, so the text of the whole export is never
built in memory (the snapshot itself is).
"""

from __future__ import annotations

import csv
import io
import json
import zipfile
from typing import BinaryIO

from backend.app.export.application.export_study import StudyExport
from backend.app.export.domain.cells import csv_cell, json_value
from backend.app.export.domain.snapshot import EntityRows

FORMAT_VERSION = 1
STUDY_ENTITY = "studies"
STUDY_KEY = "study"
MANIFEST = "manifest.json"
CSV_DELIMITER = ";"


def _dump(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _record(entity: EntityRows, row: tuple) -> dict:
    return {column: json_value(value) for column, value in zip(entity.columns, row, strict=True)}


def write_json(export: StudyExport, out: BinaryIO) -> None:
    """`{format_version, exported_at, study, <entity>: [rows], ...}`."""
    out.write(b'{"format_version":%d,"exported_at":%s' % (FORMAT_VERSION, _dump(_iso(export))))
    for entity in export.snapshot.entities:
        if entity.name == STUDY_ENTITY:
            study = _record(entity, entity.rows[0]) if entity.rows else None
            out.write(b',"%s":%s' % (STUDY_KEY.encode(), _dump(study)))
            continue
        out.write(b",%s:[" % _dump(entity.name))
        for position, row in enumerate(entity.rows):
            out.write((b"," if position else b"") + _dump(_record(entity, row)))
        out.write(b"]")
    out.write(b"}")


def _iso(export: StudyExport) -> str:
    return export.exported_at.isoformat()


def _csv_name(entity: EntityRows) -> str:
    return f"{entity.name}.csv"


def _manifest(export: StudyExport) -> bytes:
    manifest = {
        "format_version": FORMAT_VERSION,
        "exported_at": _iso(export),
        "entities": [
            {
                "name": entity.name,
                "file": _csv_name(entity),
                "columns": list(entity.columns),
                "rows": len(entity.rows),
            }
            for entity in export.snapshot.entities
        ],
    }
    return json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")


def write_zip(export: StudyExport, out: BinaryIO) -> None:
    """`manifest.json` and one CSV per entity: UTF-8 with BOM, `;` as separator."""
    stamp = export.exported_at.timetuple()[:6]
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(_entry(MANIFEST, stamp), _manifest(export))
        for entity in export.snapshot.entities:
            with archive.open(_entry(_csv_name(entity), stamp), "w") as raw:
                text = io.TextIOWrapper(raw, encoding="utf-8-sig", newline="")
                writer = csv.writer(text, delimiter=CSV_DELIMITER, lineterminator="\r\n")
                writer.writerow(entity.columns)
                for row in entity.rows:
                    writer.writerow([csv_cell(value) for value in row])
                text.flush()
                text.detach()


def _entry(name: str, stamp: tuple[int, ...]) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name, date_time=stamp)  # type: ignore[arg-type]
    info.compress_type = zipfile.ZIP_DEFLATED
    return info

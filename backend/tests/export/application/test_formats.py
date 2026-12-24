"""The two output formats of the study export (RGB-44): one JSON document and a zip of CSVs."""

import csv
import io
import json
import zipfile
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from uuid import UUID

from backend.app.export.application.export_study import StudyExport
from backend.app.export.application.formats import write_json, write_zip
from backend.app.export.domain.snapshot import EntityRows, StudySnapshot

STUDY = "11111111-1111-1111-1111-111111111111"
EXPORTED_AT = datetime(2026, 12, 23, 14, 5, tzinfo=timezone(timedelta(hours=1)))


def an_export():
    snapshot = StudySnapshot(
        STUDY,
        (
            EntityRows(
                "studies",
                ("id", "name", "created_at"),
                (
                    (
                        UUID(STUDY),
                        "Estudio ñandú (sample)",
                        datetime(2026, 1, 5, 9, tzinfo=timezone.utc),
                    ),
                ),
            ),
            EntityRows(
                "projects",
                ("code", "name", "budget", "paused", "due", "extra"),
                (
                    (
                        "PRY-1",
                        '=HYPERLINK("x")',
                        Decimal("-10.50"),
                        False,
                        date(2026, 2, 1),
                        {"a": [1]},
                    ),
                    ("PRY-2", "-5 m² € (sample)", None, True, None, None),
                ),
            ),
            EntityRows("risks", ("id", "description"), ()),
        ),
    )
    return StudyExport(snapshot, EXPORTED_AT)


def render(writer):
    out = io.BytesIO()
    writer(an_export(), out)
    return out.getvalue()


class TestJson:
    def test_the_document_has_version_time_study_and_one_key_per_entity(self):
        document = json.loads(render(write_json))

        assert list(document) == ["format_version", "exported_at", "study", "projects", "risks"]
        assert document["format_version"] == 1
        assert document["exported_at"] == "2026-12-23T14:05:00+01:00"

    def test_the_study_is_one_object_with_dates_in_madrid(self):
        study = json.loads(render(write_json))["study"]

        assert study == {
            "id": STUDY,
            "name": "Estudio ñandú (sample)",
            "created_at": "2026-01-05T10:00:00+01:00",
        }

    def test_entities_are_lists_of_rows_with_typed_values(self):
        document = json.loads(render(write_json))

        assert document["projects"][0] == {
            "code": "PRY-1",
            "name": '=HYPERLINK("x")',  # JSON is data, not a spreadsheet: no quote is added
            "budget": "-10.50",
            "paused": False,
            "due": "2026-02-01",
            "extra": {"a": [1]},
        }
        assert document["projects"][1]["budget"] is None
        assert document["risks"] == []

    def test_accents_travel_as_utf8_not_escapes(self):
        assert "ñandú".encode() in render(write_json)

    def test_a_study_row_that_is_not_visible_is_null(self):
        out = io.BytesIO()
        empty = StudyExport(
            StudySnapshot(STUDY, (EntityRows("studies", ("id",), ()),)), EXPORTED_AT
        )

        write_json(empty, out)

        assert json.loads(out.getvalue())["study"] is None


def read_zip(data=None):
    return zipfile.ZipFile(io.BytesIO(data or render(write_zip)))


class TestZip:
    def test_it_has_the_manifest_first_and_one_csv_per_entity_including_the_study(self):
        assert read_zip().namelist() == [
            "manifest.json",
            "studies.csv",
            "projects.csv",
            "risks.csv",
        ]

    def test_the_manifest_lists_entities_columns_and_row_counts(self):
        manifest = json.loads(read_zip().read("manifest.json"))

        assert manifest["format_version"] == 1
        assert manifest["exported_at"] == "2026-12-23T14:05:00+01:00"
        assert manifest["entities"] == [
            {
                "name": "studies",
                "file": "studies.csv",
                "columns": ["id", "name", "created_at"],
                "rows": 1,
            },
            {
                "name": "projects",
                "file": "projects.csv",
                "columns": ["code", "name", "budget", "paused", "due", "extra"],
                "rows": 2,
            },
            {"name": "risks", "file": "risks.csv", "columns": ["id", "description"], "rows": 0},
        ]

    def test_each_csv_is_utf8_with_bom_semicolon_and_crlf(self):
        raw = read_zip().read("projects.csv")

        assert raw.startswith(b"\xef\xbb\xbf")
        assert raw.decode("utf-8-sig").startswith("code;name;budget;paused;due;extra\r\n")

    def test_rows_follow_the_order_of_the_snapshot_and_types_are_written_plainly(self):
        raw = read_zip().read("projects.csv").decode("utf-8-sig")
        rows = list(csv.reader(io.StringIO(raw, newline=""), delimiter=";"))

        assert rows[1] == [
            "PRY-1",
            '\'=HYPERLINK("x")',
            "-10.50",
            "false",
            "2026-02-01",
            '{"a": [1]}',
        ]
        assert rows[2] == ["PRY-2", "'-5 m² € (sample)", "", "true", "", ""]

    def test_an_empty_entity_still_has_its_header(self):
        raw = read_zip().read("risks.csv")

        assert raw.decode("utf-8-sig") == "id;description\r\n"

    def test_a_value_with_the_separator_or_quotes_is_quoted(self):
        snapshot = StudySnapshot(
            STUDY, (EntityRows("risks", ("id", "description"), (("1", 'a;b "c"\nd'),)),)
        )
        out = io.BytesIO()
        write_zip(StudyExport(snapshot, EXPORTED_AT), out)

        raw = read_zip(out.getvalue()).read("risks.csv").decode("utf-8-sig")
        rows = list(csv.reader(io.StringIO(raw, newline=""), delimiter=";"))

        assert rows[1] == ["1", 'a;b "c"\nd']

    def test_the_zip_is_valid(self):
        assert read_zip().testzip() is None

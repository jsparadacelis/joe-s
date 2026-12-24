"""RGB-44 export routes over the in-memory ports: authority by role, headers, formats, audit of
refusals and successes, isolation between studies. No database."""

import io
import json
import re
import zipfile

import pytest
from pypdf import PdfReader

from backend.tests.support.fake_app import STUDY_A, STUDY_B, USER, fake_client
from backend.tests.support.in_memory import FakeDatabase

CODE = "PRY-2026-001"
JSON_URL = "/api/export/study.json"
ZIP_URL = "/api/export/study.zip"
PDF_URL = f"/api/projects/{CODE}/sheet.pdf"
OTHERS = [
    "project_director",
    "technical_lead",
    "architect",
    "site_collaborator",
    "administration",
]


@pytest.fixture
def db():
    database = FakeDatabase()
    database.add_study(STUDY_A, "Estudio A (sample)")
    database.add_study(STUDY_B, "Estudio B (sample)")
    database.add_project(STUDY_A, CODE, phase=1, name="Casa A (sample)")
    database.add_project(STUDY_A, "PRY-2026-002", phase=0, name="Oportunidad A (sample)")
    database.add_project(STUDY_B, "PRY-2026-009", phase=3, name="Casa B secreta (sample)")
    return database


@pytest.fixture
def client_for(db):
    def make(role="partner", study_id=STUDY_A):
        return fake_client(db, dev_study_id=study_id, dev_role=role, dev_user_id=USER)

    return make


def audit(db, entity):
    return [(e.action, e.outcome.value, e.new_value) for e in db.audit_events if e.entity == entity]


class TestAuthority:
    @pytest.mark.parametrize("role", ["partner", "director"])
    @pytest.mark.parametrize("url", [JSON_URL, ZIP_URL, PDF_URL])
    def test_partner_and_director_download(self, client_for, role, url):
        assert client_for(role).get(url).status_code == 200

    @pytest.mark.parametrize("role", OTHERS)
    @pytest.mark.parametrize("url", [JSON_URL, ZIP_URL, PDF_URL])
    def test_every_other_role_gets_403_with_the_standard_error_body(self, client_for, role, url):
        response = client_for(role).get(url)

        assert response.status_code == 403
        assert response.json()["detail"]["code"] == "no_authority"
        assert response.json()["detail"]["message"].startswith("Solo un socio o un director")

    @pytest.mark.parametrize("url", [JSON_URL, ZIP_URL])
    def test_a_refusal_carries_no_data_and_is_audited(self, db, client_for, url):
        response = client_for("architect").get(url)

        assert "Casa A" not in response.text
        action = "export_json" if url == JSON_URL else "export_zip"
        assert audit(db, "study_export") == [(action, "rejected", {"error": "no_authority"})]

    def test_a_refusal_of_the_pdf_is_audited_and_does_not_reveal_if_the_project_exists(
        self, db, client_for
    ):
        missing = client_for("architect").get("/api/projects/NOPE-1/sheet.pdf")
        existing = client_for("architect").get(PDF_URL)

        assert missing.status_code == existing.status_code == 403
        assert missing.json() == existing.json()
        assert [a[:2] for a in audit(db, "project_sheet")] == [("export_pdf", "rejected")] * 2


class TestJson:
    def test_the_document_and_its_headers(self, client_for):
        response = client_for().get(JSON_URL)
        document = response.json()

        assert response.headers["content-type"].startswith("application/json")
        assert response.headers["cache-control"] == "no-store"
        assert re.fullmatch(
            r'attachment; filename="rgb-study-\d{4}-\d{2}-\d{2}\.json"',
            response.headers["content-disposition"],
        )
        assert int(response.headers["content-length"]) == len(response.content)
        assert document["format_version"] == 1
        assert re.fullmatch(
            r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}.*[+-]0[12]:00", document["exported_at"]
        )
        assert document["study"] == {"id": STUDY_A, "name": "Estudio A (sample)"}
        assert [p["code"] for p in document["projects"]] == ["PRY-2026-001", "PRY-2026-002"]

    def test_study_a_never_gets_study_b(self, client_for):
        text = client_for(study_id=STUDY_A).get(JSON_URL).text
        other = client_for(study_id=STUDY_B).get(JSON_URL).json()

        assert "secreta" not in text and STUDY_B not in text
        assert [p["code"] for p in other["projects"]] == ["PRY-2026-009"]
        assert "Casa A" not in json.dumps(other)

    def test_the_success_is_audited_with_counts_only(self, db, client_for):
        client_for().get(JSON_URL)

        assert audit(db, "study_export") == [
            ("export_json", "ok", {"counts": {"studies": 1, "projects": 2, "audit_events": 0}})
        ]
        assert "Casa A" not in repr(db.audit_events)


class TestZip:
    def test_a_manifest_and_a_csv_per_entity(self, client_for):
        response = client_for().get(ZIP_URL)
        archive = zipfile.ZipFile(io.BytesIO(response.content))

        assert response.headers["content-type"] == "application/zip"
        assert response.headers["cache-control"] == "no-store"
        assert re.fullmatch(
            r'attachment; filename="rgb-study-\d{4}-\d{2}-\d{2}\.zip"',
            response.headers["content-disposition"],
        )
        assert archive.namelist() == [
            "manifest.json",
            "studies.csv",
            "projects.csv",
            "audit_events.csv",
        ]
        manifest = json.loads(archive.read("manifest.json"))
        assert [(e["name"], e["rows"]) for e in manifest["entities"]] == [
            ("studies", 1),
            ("projects", 2),
            ("audit_events", 0),
        ]
        assert archive.read("projects.csv").startswith(b"\xef\xbb\xbfcode;name;current_phase\r\n")

    def test_the_audit_log_of_a_previous_export_is_part_of_the_next_one(self, client_for):
        client = client_for()
        client.get(JSON_URL)

        archive = zipfile.ZipFile(io.BytesIO(client.get(ZIP_URL).content))

        assert b"study_export;export_json;ok" in archive.read("audit_events.csv")


class TestPdf:
    def test_a_live_sheet(self, db, client_for):
        response = client_for().get(PDF_URL)
        text = PdfReader(io.BytesIO(response.content)).pages[0].extract_text()

        assert response.headers["content-type"] == "application/pdf"
        assert response.headers["cache-control"] == "no-store"
        assert response.headers["content-disposition"] == (
            'attachment; filename="rgb-sheet-PRY-2026-001.pdf"'
        )
        assert "Ficha de proyecto" in text and CODE in text and "En curso" in text
        assert audit(db, "project_sheet") == [("export_pdf", "ok", {"version": "in_progress"})]

    def test_a_frozen_sheet(self, db, client_for):
        db.add_project(STUDY_A, "PRY-2026-003", phase=4, name="Casa congelada (sample)")

        response = client_for().get("/api/projects/PRY-2026-003/sheet.pdf")
        text = PdfReader(io.BytesIO(response.content)).pages[0].extract_text()

        assert "Congelada (versión 1)" in text
        assert audit(db, "project_sheet")[-1][2] == {"version": "frozen"}

    def test_an_opportunity_has_no_sheet_yet(self, db, client_for):
        response = client_for().get("/api/projects/PRY-2026-002/sheet.pdf")

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "sheet_not_found"
        assert audit(db, "project_sheet") == []

    def test_an_unknown_project_and_a_project_of_another_study_are_404(self, client_for):
        client = client_for()

        assert client.get("/api/projects/NOPE-1/sheet.pdf").status_code == 404
        other = client.get("/api/projects/PRY-2026-009/sheet.pdf")
        assert other.status_code == 404
        assert other.json()["detail"]["code"] == "project_not_found"

    def test_an_unsafe_code_gives_a_safe_file_name(self, db, client_for):
        db.add_project(STUDY_A, 'PRY "ñ"; x..\\y\r\nz', phase=1, name="Raro (sample)")

        response = client_for().get('/api/projects/PRY "ñ"; x..%5Cy%0D%0Az/sheet.pdf')

        name = re.search(r'filename="([^"]*)"', response.headers["content-disposition"]).group(1)
        assert re.fullmatch(r"[A-Za-z0-9._-]+", name)


class TestCors:
    def test_the_front_may_read_the_file_name(self, client_for):
        response = client_for().get(JSON_URL, headers={"Origin": "http://localhost:3000"})

        assert response.headers["access-control-allow-origin"] == "http://localhost:3000"
        assert "Content-Disposition" in response.headers["access-control-expose-headers"]

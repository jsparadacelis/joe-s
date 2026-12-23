"""RGB-44 export against real Postgres, end to end over HTTP: the real snapshot under RLS, the
audit written for refusals and successes, and nothing of another study."""

import io
import json
import zipfile

import psycopg
import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader

from backend.app.api.dependencies import get_settings
from backend.app.api.main import create_app
from backend.app.export.domain.entities import exported_names
from backend.app.shared.config import Settings

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
CODE = "PRY-2026-001"
USER = "demo-user"


@pytest.fixture
def url(schema_url):
    url, _ = schema_url
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO studies (id, name) VALUES (%s, 'Estudio A (sample)'), "
            "(%s, 'Estudio B secreto (sample)')",
            (STUDY_A, STUDY_B),
        )
        for study, code, name, phase in (
            (STUDY_A, CODE, "Casa A (sample)", 1),
            (STUDY_A, "PRY-2026-002", "Oportunidad A (sample)", 0),
            (STUDY_B, "PRY-2026-009", "Casa B secreta (sample)", 3),
        ):
            admin.execute(
                "INSERT INTO projects (study_id, code, name, current_phase) VALUES (%s, %s, %s, %s)",
                (study, code, name, phase),
            )
            admin.execute(
                "INSERT INTO opportunities (study_id, project_id, client, location, project_type) "
                "SELECT study_id, id, 'Cliente (sample)', 'Sevilla (sample)', 'industrial' "
                "FROM projects WHERE code = %s",
                (code,),
            )
        admin.execute(
            "INSERT INTO study_members (study_id, email, role, status, user_id, invited_by) "
            "VALUES (%s, 'ana@example.test', 'partner', 'active', %s, 'seed')",
            (STUDY_A, USER),
        )
    return url


@pytest.fixture
def client_for(url):
    def make(role="partner", study_id=STUDY_A):
        settings = Settings(
            _env_file=None,
            database_url=url,
            dev_study_id=study_id,
            dev_role=role,
            dev_user_id=USER,
        )
        app = create_app(settings)
        app.dependency_overrides[get_settings] = lambda: settings
        return TestClient(app)

    return make


def audit_rows(url, entity):
    with psycopg.connect(url, autocommit=True) as admin:
        return admin.execute(
            "SELECT study_id::text, user_id, action, outcome, new_value FROM audit_events "
            "WHERE entity = %s ORDER BY id",
            (entity,),
        ).fetchall()


def test_the_json_has_every_entity_and_only_the_study_of_the_caller(client_for):
    response = client_for().get("/api/export/study.json")
    document = response.json()

    assert response.status_code == 200
    assert list(document) == [
        "format_version",
        "exported_at",
        "study",
        *[name for name in exported_names() if name != "studies"],
    ]
    assert document["study"]["name"] == "Estudio A (sample)"
    assert [p["code"] for p in document["projects"]] == ["PRY-2026-001", "PRY-2026-002"]
    assert "secret" not in response.text and STUDY_B not in response.text
    # who did it is the member's email, never the Supabase subject
    assert document["study_members"][0]["email"] == "ana@example.test"
    assert "user_id" not in document["study_members"][0]


def test_study_b_gets_its_own_data_only(client_for):
    document = client_for(study_id=STUDY_B).get("/api/export/study.json").json()

    assert [p["code"] for p in document["projects"]] == ["PRY-2026-009"]
    assert "Casa A" not in json.dumps(document)


def test_the_zip_matches_the_json_row_for_row(client_for):
    client = client_for()
    document = client.get("/api/export/study.json").json()
    archive = zipfile.ZipFile(io.BytesIO(client.get("/api/export/study.zip").content))
    manifest = json.loads(archive.read("manifest.json"))

    assert [e["name"] for e in manifest["entities"]] == list(exported_names())
    counts = {e["name"]: e["rows"] for e in manifest["entities"]}
    assert counts["projects"] == len(document["projects"]) == 2
    assert counts["studies"] == 1
    assert archive.read("projects.csv").decode("utf-8-sig").count("\r\n") == 3


def test_a_success_and_a_refusal_are_both_audited_for_real(url, client_for):
    client_for().get("/api/export/study.json")
    refused = client_for("architect").get("/api/export/study.zip")

    assert refused.status_code == 403
    rows = audit_rows(url, "study_export")
    assert [(r[0], r[1], r[2], r[3]) for r in rows] == [
        (STUDY_A, USER, "export_json", "ok"),
        (STUDY_A, USER, "export_zip", "rejected"),
    ]
    counts = rows[0][4]["counts"]
    assert counts["projects"] == 2 and counts["studies"] == 1
    assert rows[1][4] == {"error": "no_authority"}
    assert "Casa A" not in repr(rows)


def test_the_pdf_of_a_live_sheet_and_its_audit(url, client_for):
    response = client_for().get(f"/api/projects/{CODE}/sheet.pdf")
    text = PdfReader(io.BytesIO(response.content)).pages[0].extract_text()

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert CODE in text and "Casa A (sample)" in text and "En curso" in text
    assert [(r[2], r[3], r[4]) for r in audit_rows(url, "project_sheet")] == [
        ("export_pdf", "ok", {"version": "in_progress"})
    ]


def test_the_pdf_of_another_study_or_of_an_opportunity_is_404(client_for):
    client = client_for()

    assert client.get("/api/projects/PRY-2026-009/sheet.pdf").status_code == 404
    assert client.get("/api/projects/PRY-2026-002/sheet.pdf").status_code == 404


def test_the_pdf_is_refused_to_other_roles_and_audited(url, client_for):
    response = client_for("project_director").get(f"/api/projects/{CODE}/sheet.pdf")

    assert response.status_code == 403
    assert [(r[2], r[3]) for r in audit_rows(url, "project_sheet")] == [("export_pdf", "rejected")]

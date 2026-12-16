"""RGB-38 against real Postgres: the change log over HTTP, permissions by role
(AUTH_MODE=dev: the functions in the project come from the studio role), RLS and audit.

The composition root wires `PostgresChangeRequests`, `PostgresDeliverableDirectory`, the
project roles and `PostgresAuditLog` in one RLS-scoped transaction per request.
"""

import psycopg
import pytest
from fastapi.testclient import TestClient

from backend.app.api.dependencies import get_settings
from backend.app.api.main import create_app
from backend.app.shared.config import Settings
from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations
from backend.tests.changes.application.support import DATA, DECIDERS, EDITORS, LINK

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
CODE = "PRY-2026-001"
OTHER_CODE = "PRY-2026-002"
URL = f"/api/projects/{CODE}/change-requests"
USER = "demo-user"
UNKNOWN = "00000000-0000-0000-0000-000000000000"
FORM = {**DATA, "affected_documents": [LINK]}


def seed(url):
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO studies (id, name) VALUES (%s, 'A (sample)'), (%s, 'B (sample)')",
            (STUDY_A, STUDY_B),
        )
        admin.execute(
            "INSERT INTO projects (study_id, code, name, current_phase) VALUES "
            "(%s, %s, 'House (sample)', 4), (%s, %s, 'Other house (sample)', 4)",
            (STUDY_A, CODE, STUDY_A, OTHER_CODE),
        )


@pytest.fixture
def url(schema_url):
    url, _ = schema_url
    apply_migrations(url, MIGRATIONS_DIR)
    seed(url)
    return url


@pytest.fixture
def client_for():
    def make(url, study_id=STUDY_A, role="project_director", qualifications=()):
        settings = Settings(
            _env_file=None,
            database_url=url,
            dev_study_id=study_id,
            dev_role=role,
            dev_user_id=USER,
            dev_qualifications=list(qualifications),
        )
        app = create_app(settings)
        app.dependency_overrides[get_settings] = lambda: settings
        return TestClient(app)

    return make


def rows(url, sql, params=()):
    with psycopg.connect(url, autocommit=True) as admin:
        return admin.execute(sql, params).fetchall()


def audit_trail(url):
    return rows(
        url,
        "SELECT entity, action, outcome, version FROM audit_events "
        "WHERE entity = 'change_request' ORDER BY created_at, id",
    )


def create(client, data=FORM):
    return client.post(URL, json=data)


def transition(client, change_id, action, **decision):
    return client.post(f"{URL}/{change_id}/transitions", json={"action": action, **decision})


def decide(client, change_id, action, date="2026-12-15", medium="email"):
    return transition(client, change_id, action, decision_date=date, decision_medium=medium)


def a_deliverable(client, code=CODE):
    response = client.post(
        f"/api/projects/{code}/deliverables",
        json={"name": "Memoria (sample)", "folder_link": LINK},
    )
    assert response.status_code == 201
    return response.json()["id"]


class TestFlow:
    def test_proposed_analyzed_approved_implemented(self, url, client_for):
        director = client_for(url, role="project_director")
        architect = client_for(url, role="architect")

        created = create(architect)
        assert created.status_code == 201
        change = created.json()
        change_id = change["id"]
        assert (change["status"], change["version"]) == ("proposed", 1)
        assert change["impact"] == FORM["impact"]
        assert change["permissions"] == {"can_edit": True, "actions": ["analyze"]}

        edited = architect.patch(f"{URL}/{change_id}", json={"decision": "Pendiente (sample)"})
        assert edited.status_code == 200
        assert edited.json()["decision"] == "Pendiente (sample)"

        analyzed = transition(architect, change_id, "analyze")
        assert analyzed.status_code == 200
        assert (analyzed.json()["status"], analyzed.json()["version"]) == ("analyzed", 2)
        assert analyzed.json()["permissions"]["actions"] == []

        approved = decide(director, change_id, "approve", medium="signature")
        assert approved.status_code == 200
        body = approved.json()
        assert (body["status"], body["version"]) == ("approved", 3)
        assert (body["decision_date"], body["decision_medium"], body["decided_by"]) == (
            "2026-12-15",
            "signature",
            USER,
        )
        assert body["permissions"] == {"can_edit": False, "actions": ["implement"]}

        locked = director.patch(f"{URL}/{change_id}", json={"decision": "Otra (sample)"})
        assert locked.status_code == 409
        assert locked.json()["detail"]["code"] == "change_request_locked"

        implemented = transition(architect, change_id, "implement")
        assert implemented.status_code == 200
        assert (implemented.json()["status"], implemented.json()["version"]) == (
            "implemented",
            4,
        )
        assert implemented.json()["decided_by"] == USER

        assert audit_trail(url) == [
            ("change_request", "create", "ok", 1),
            ("change_request", "update", "ok", 1),
            ("change_request", "analyze", "ok", 2),
            ("change_request", "approve", "ok", 3),
            ("change_request", "update", "rejected", 3),
            ("change_request", "implement", "ok", 4),
        ]

    def test_a_rejected_change_is_never_implemented(self, url, client_for):
        director = client_for(url)
        change_id = create(director).json()["id"]
        transition(director, change_id, "analyze")

        rejected = decide(director, change_id, "reject", medium="meeting")
        assert rejected.status_code == 200
        assert rejected.json()["status"] == "rejected"
        assert rejected.json()["permissions"] == {"can_edit": False, "actions": []}

        response = transition(director, change_id, "implement")

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "invalid_transition"
        assert rows(url, "SELECT status, version FROM change_requests") == [("rejected", 3)]
        assert audit_trail(url)[-2:] == [
            ("change_request", "reject", "ok", 3),
            ("change_request", "implement", "rejected", 3),
        ]

    def test_the_list_shows_the_changes_with_their_permissions(self, url, client_for):
        director = client_for(url)
        first = create(director).json()
        second = create(director, {**FORM, "origin": "Otra petición (sample)"}).json()
        transition(director, second["id"], "analyze")

        body = director.get(URL).json()

        assert [change["id"] for change in body] == [first["id"], second["id"]]
        assert [change["permissions"]["actions"] for change in body] == [
            ["analyze"],
            ["approve", "reject"],
        ]

    def test_a_deliverable_of_the_project_is_an_affected_document(self, url, client_for):
        director = client_for(url)
        deliverable_id = a_deliverable(director)

        response = create(director, {**FORM, "affected_documents": [LINK, deliverable_id]})

        assert response.status_code == 201
        assert response.json()["affected_documents"] == [LINK, deliverable_id]


class TestPermissions:
    @pytest.mark.parametrize(
        "role", ["partner", "director", "project_director", "technical_lead", "architect"]
    )
    def test_the_team_creates_and_analyzes(self, url, client_for, role):
        client = client_for(url, role=role)
        change_id = create(client).json()["id"]

        response = transition(client, change_id, "analyze")

        assert response.status_code == 200
        assert response.json()["status"] == "analyzed"

    @pytest.mark.parametrize("action", ["approve", "reject"])
    @pytest.mark.parametrize(
        ("role", "qualifications"),
        [
            ("partner", ()),
            ("director", ()),
            ("technical_lead", ()),
            ("architect", ()),
            ("architect", ("sponsor",)),
        ],
    )
    def test_only_the_project_director_records_the_decision(
        self, url, client_for, action, role, qualifications
    ):
        director = client_for(url)
        change_id = create(director).json()["id"]
        transition(director, change_id, "analyze")

        response = decide(
            client_for(url, role=role, qualifications=qualifications), change_id, action
        )

        assert response.status_code == 403
        assert response.json()["detail"]["code"] == "forbidden"
        assert response.json()["detail"]["allowed"] == DECIDERS
        assert rows(url, "SELECT status, decided_by FROM change_requests") == [("analyzed", None)]
        assert audit_trail(url)[-1] == ("change_request", action, "rejected", 2)

    @pytest.mark.parametrize(
        ("role", "qualifications"),
        [("administration", ()), ("administration", ("licensed_signatory",))],
    )
    def test_the_rest_only_reads(self, url, client_for, role, qualifications):
        create(client_for(url))
        reader = client_for(url, role=role, qualifications=qualifications)

        listed = reader.get(URL)
        refused = create(reader)

        assert listed.status_code == 200
        assert listed.json()[0]["permissions"] == {"can_edit": False, "actions": []}
        assert refused.status_code == 403
        assert refused.json()["detail"]["allowed"] == EDITORS
        assert rows(url, "SELECT count(*) FROM change_requests") == [(1,)]
        assert audit_trail(url)[-1] == ("change_request", "create", "rejected", None)


class TestErrors:
    @pytest.mark.parametrize(
        ("decision", "field"),
        [
            ({"decision_medium": "email"}, "decision_date"),
            ({"decision_date": "2026-12-15"}, "decision_medium"),
            ({"decision_date": "15/12/2026", "decision_medium": "email"}, "decision_date"),
            ({"decision_date": "2026-12-15", "decision_medium": "fax"}, "decision_medium"),
        ],
    )
    def test_the_decision_needs_a_valid_date_and_medium(self, url, client_for, decision, field):
        director = client_for(url)
        change_id = create(director).json()["id"]
        transition(director, change_id, "analyze")

        response = transition(director, change_id, "approve", **decision)

        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "invalid_field"
        assert response.json()["detail"]["field"] == field
        assert rows(url, "SELECT status, version FROM change_requests") == [("analyzed", 2)]
        assert audit_trail(url)[-1] == ("change_request", "approve", "rejected", 2)

    def test_an_invalid_form_is_422_and_audited(self, url, client_for):
        impact = {**FORM["impact"], "regulation": {"applies": True, "description": ""}}

        response = create(client_for(url), {**FORM, "impact": impact})

        assert response.status_code == 422
        assert response.json()["detail"]["field"] == "impact.regulation"
        assert rows(url, "SELECT count(*) FROM change_requests") == [(0,)]
        assert audit_trail(url) == [("change_request", "create", "rejected", None)]

    def test_a_deliverable_of_another_project_is_refused(self, url, client_for):
        director = client_for(url)
        foreign = a_deliverable(director, OTHER_CODE)

        response = create(director, {**FORM, "affected_documents": [foreign]})

        assert response.status_code == 422
        assert response.json()["detail"]["field"] == "affected_documents"
        assert rows(url, "SELECT count(*) FROM change_requests") == [(0,)]

    def test_an_invalid_transition_is_409_and_audited(self, url, client_for):
        director = client_for(url)
        change_id = create(director).json()["id"]

        response = decide(director, change_id, "approve")

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "invalid_transition"
        assert audit_trail(url) == [
            ("change_request", "create", "ok", 1),
            ("change_request", "approve", "rejected", 1),
        ]

    def test_unknown_project_is_404(self, url, client_for):
        response = client_for(url).get("/api/projects/PRY-2026-999/change-requests")

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "project_not_found"

    @pytest.mark.parametrize("change_id", [UNKNOWN, "change-request-1"])
    def test_unknown_change_is_404_and_not_audited(self, url, client_for, change_id):
        client = client_for(url)

        edited = client.patch(f"{URL}/{change_id}", json={"cause": "x"})
        moved = transition(client, change_id, "analyze")

        assert edited.status_code == moved.status_code == 404
        assert edited.json()["detail"]["code"] == "change_request_not_found"
        assert audit_trail(url) == []

    def test_a_change_of_another_project_is_404(self, url, client_for):
        client = client_for(url)
        change_id = create(client).json()["id"]

        response = client.patch(
            f"/api/projects/{OTHER_CODE}/change-requests/{change_id}", json={"cause": "x"}
        )

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "change_request_not_found"

    def test_another_study_gets_404_and_changes_nothing(self, url, client_for):
        change_id = create(client_for(url)).json()["id"]
        outsider = client_for(url, study_id=STUDY_B)

        assert outsider.get(URL).status_code == 404
        assert create(outsider).status_code == 404
        assert outsider.patch(f"{URL}/{change_id}", json={"cause": "x"}).status_code == 404
        assert rows(url, "SELECT count(*), max(cause) FROM change_requests") == [(1, FORM["cause"])]

    def test_a_failed_edit_keeps_the_previous_content(self, url, client_for):
        client = client_for(url)
        change_id = create(client).json()["id"]

        response = client.patch(f"{URL}/{change_id}", json={"origin": " "})

        assert response.status_code == 422
        assert client.get(URL).json()[0]["origin"] == FORM["origin"]

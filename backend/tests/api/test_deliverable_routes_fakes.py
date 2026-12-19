"""RGB-36 deliverable routes over the in-memory repositories: listing, permissions by role
(AUTH_MODE=dev: the functions in the project come from the studio role), validation errors and
audit, with no database.

The whole documentary lifecycle against Postgres (immutable issued versions) and RLS between
studies stay in `test_deliverable_routes_postgres.py`.
"""

import pytest

from backend.tests.support.fake_app import STUDY_A, STUDY_B, USER, fake_client
from backend.tests.support.in_memory import FakeDatabase

CODE = "PRY-2026-001"
URL = f"/api/projects/{CODE}/deliverables"
NAME = "Memoria de proyecto básico (sample)"
LINK = "https://example.test/documents/basico"
EDITORS = [
    "Socio",
    "Director",
    "Director de proyecto",
    "Líder técnico",
    "Arquitecto",
    "Colaborador de obra",
]


@pytest.fixture
def db():
    database = FakeDatabase()
    database.add_study(STUDY_A, "A (sample)")
    database.add_study(STUDY_B, "B (sample)")
    database.add_project(STUDY_A, CODE, phase=4, name="House (sample)")
    return database


@pytest.fixture
def client_for(db):
    def make(study_id=STUDY_A, role="project_director", qualifications=()):
        return fake_client(
            db,
            dev_study_id=study_id,
            dev_role=role,
            dev_user_id=USER,
            dev_qualifications=list(qualifications),
        )

    return make


def audit_actions(db):
    return [(e.entity, e.action, e.outcome.value) for e in db.audit_events]


def statuses(db):
    return [deliverable.status.value for deliverable in db.deliverables.values()]


def create(client, name=NAME, link=LINK):
    return client.post(URL, json={"name": name, "folder_link": link})


def transition(client, deliverable_id, action):
    return client.post(f"{URL}/{deliverable_id}/transitions", json={"action": action})


class TestFlow:
    def test_the_list_shows_the_status_version_and_permissions(self, client_for):
        editor = client_for(role="project_director")
        deliverable = create(editor).json()

        body = editor.get(URL).json()

        assert len(body) == 1
        assert body[0]["id"] == deliverable["id"]
        assert (body[0]["status"], body[0]["version"]) == ("draft", 1)
        assert body[0]["permissions"] == {"can_edit": True, "actions": ["submit", "archive"]}

    def test_a_rejected_permission_is_audited(self, db, client_for):
        signatory = client_for(role="administration", qualifications=("licensed_signatory",))

        response = create(signatory)

        assert response.status_code == 403
        assert response.json()["detail"]["code"] == "forbidden"
        assert response.json()["detail"]["allowed"] == EDITORS
        assert db.deliverables == {}
        assert audit_actions(db) == [("deliverable", "create", "rejected")]


class TestPermissions:
    @pytest.mark.parametrize("role", ["partner", "director", "project_director", "architect"])
    def test_the_team_creates_and_submits(self, client_for, role):
        client = client_for(role=role)
        deliverable = create(client).json()

        response = transition(client, deliverable["id"], "submit")

        assert response.status_code == 200
        assert response.json()["status"] == "in_review"

    @pytest.mark.parametrize(
        ("role", "qualifications"),
        [
            ("partner", ()),
            ("director", ()),
            ("project_director", ()),
            ("architect", ()),
            ("administration", ("licensed_signatory",)),
        ],
    )
    def test_only_the_technical_lead_approves(self, db, client_for, role, qualifications):
        editor = client_for(role="project_director")
        deliverable = create(editor).json()
        transition(editor, deliverable["id"], "submit")

        response = transition(
            client_for(role=role, qualifications=qualifications), deliverable["id"], "approve"
        )

        assert response.status_code == 403
        assert response.json()["detail"]["code"] == "forbidden"
        assert response.json()["detail"]["allowed"] == ["Líder técnico"]
        assert statuses(db) == ["in_review"]

    @pytest.mark.parametrize(
        ("role", "qualifications"),
        [
            ("partner", ()),
            ("director", ()),
            ("project_director", ()),
            ("architect", ()),
            ("technical_lead", ()),
        ],
    )
    def test_only_the_signatory_issues(self, db, client_for, role, qualifications):
        editor = client_for(role="project_director")
        deliverable = create(editor).json()
        transition(editor, deliverable["id"], "submit")
        transition(client_for(role="technical_lead"), deliverable["id"], "approve")

        response = transition(
            client_for(role=role, qualifications=qualifications), deliverable["id"], "issue"
        )

        assert response.status_code == 403
        assert response.json()["detail"]["allowed"] == ["Firmante habilitado"]
        assert db.deliverable_versions == {}

    @pytest.mark.parametrize(
        ("role", "qualifications"),
        [("administration", ()), ("administration", ("licensed_signatory",))],
    )
    def test_the_rest_only_reads(self, client_for, role, qualifications):
        create(client_for(role="project_director"))

        response = client_for(role=role, qualifications=qualifications).get(URL)

        assert response.status_code == 200
        assert response.json()[0]["permissions"] == {"can_edit": False, "actions": []}


class TestErrors:
    def test_an_invalid_link_is_422_invalid_link_and_audited(self, db, client_for):
        response = create(client_for(), link="ftp://example.test/a")

        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "invalid_link"
        assert db.deliverables == {}
        assert audit_actions(db) == [("deliverable", "create", "rejected")]

    def test_an_invalid_transition_is_409_and_audited(self, db, client_for):
        client = client_for()
        deliverable = create(client).json()

        response = transition(client, deliverable["id"], "issue")

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "invalid_transition"
        assert audit_actions(db) == [
            ("deliverable", "create", "ok"),
            ("deliverable", "issue", "rejected"),
        ]

    def test_unknown_project_is_404(self, client_for):
        assert client_for().get("/api/projects/PRY-2026-999/deliverables").status_code == 404

    def test_unknown_deliverable_is_404(self, client_for):
        response = client_for().patch(
            f"{URL}/00000000-0000-0000-0000-000000000000", json={"name": "x"}
        )

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "deliverable_not_found"

    def test_a_failed_edit_keeps_the_previous_content(self, client_for):
        client = client_for()
        deliverable = create(client).json()

        response = client.patch(f"{URL}/{deliverable['id']}", json={"folder_link": "ftp://x"})

        assert response.status_code == 422
        assert client.get(URL).json()[0]["folder_link"] == LINK

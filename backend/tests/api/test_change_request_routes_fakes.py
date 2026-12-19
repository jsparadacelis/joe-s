"""RGB-38 change log routes over the in-memory repositories: the list, permissions by role
(AUTH_MODE=dev: the functions in the project come from the studio role), validation errors and
audit, with no database.

The whole flow against Postgres and RLS between studies stay in
`test_change_request_routes_postgres.py`.
"""

import pytest

from backend.tests.changes.application.support import DATA, DECIDERS, EDITORS, LINK
from backend.tests.support.fake_app import STUDY_A, STUDY_B, USER, fake_client
from backend.tests.support.in_memory import FakeDatabase

CODE = "PRY-2026-001"
OTHER_CODE = "PRY-2026-002"
URL = f"/api/projects/{CODE}/change-requests"
UNKNOWN = "00000000-0000-0000-0000-000000000000"
FORM = {**DATA, "affected_documents": [LINK]}


@pytest.fixture
def db():
    database = FakeDatabase()
    database.add_study(STUDY_A, "A (sample)")
    database.add_study(STUDY_B, "B (sample)")
    database.add_project(STUDY_A, CODE, phase=4, name="House (sample)")
    database.add_project(STUDY_A, OTHER_CODE, phase=4, name="Other house (sample)")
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


def audit_trail(db):
    return [
        (e.entity, e.action, e.outcome.value, e.version)
        for e in db.audit_events
        if e.entity == "change_request"
    ]


def changes(db):
    return [(change.status.value, change.version) for change in db.change_requests.values()]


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
    def test_a_rejected_change_is_never_implemented(self, db, client_for):
        director = client_for()
        change_id = create(director).json()["id"]
        transition(director, change_id, "analyze")

        rejected = decide(director, change_id, "reject", medium="meeting")
        assert rejected.status_code == 200
        assert rejected.json()["status"] == "rejected"
        assert rejected.json()["permissions"] == {"can_edit": False, "actions": []}

        response = transition(director, change_id, "implement")

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "invalid_transition"
        assert changes(db) == [("rejected", 3)]
        assert audit_trail(db)[-2:] == [
            ("change_request", "reject", "ok", 3),
            ("change_request", "implement", "rejected", 3),
        ]

    def test_the_list_shows_the_changes_with_their_permissions(self, db, client_for):
        director = client_for()
        first = create(director).json()
        second = create(director, {**FORM, "origin": "Otra petición (sample)"}).json()
        transition(director, second["id"], "analyze")

        body = director.get(URL).json()

        assert [change["id"] for change in body] == [first["id"], second["id"]]
        assert [change["permissions"]["actions"] for change in body] == [
            ["analyze"],
            ["approve", "reject"],
        ]

    def test_a_deliverable_of_the_project_is_an_affected_document(self, db, client_for):
        director = client_for()
        deliverable_id = a_deliverable(director)

        response = create(director, {**FORM, "affected_documents": [LINK, deliverable_id]})

        assert response.status_code == 201
        assert response.json()["affected_documents"] == [LINK, deliverable_id]


class TestPermissions:
    @pytest.mark.parametrize(
        "role", ["partner", "director", "project_director", "technical_lead", "architect"]
    )
    def test_the_team_creates_and_analyzes(self, db, client_for, role):
        client = client_for(role=role)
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
        self, db, client_for, action, role, qualifications
    ):
        director = client_for()
        change_id = create(director).json()["id"]
        transition(director, change_id, "analyze")

        response = decide(client_for(role=role, qualifications=qualifications), change_id, action)

        assert response.status_code == 403
        assert response.json()["detail"]["code"] == "forbidden"
        assert response.json()["detail"]["allowed"] == DECIDERS
        assert [(c.status.value, c.decided_by) for c in db.change_requests.values()] == [
            ("analyzed", None)
        ]
        assert audit_trail(db)[-1] == ("change_request", action, "rejected", 2)

    @pytest.mark.parametrize(
        ("role", "qualifications"),
        [("administration", ()), ("administration", ("licensed_signatory",))],
    )
    def test_the_rest_only_reads(self, db, client_for, role, qualifications):
        create(client_for())
        reader = client_for(role=role, qualifications=qualifications)

        listed = reader.get(URL)
        refused = create(reader)

        assert listed.status_code == 200
        assert listed.json()[0]["permissions"] == {"can_edit": False, "actions": []}
        assert refused.status_code == 403
        assert refused.json()["detail"]["allowed"] == EDITORS
        assert len(db.change_requests) == 1
        assert audit_trail(db)[-1] == ("change_request", "create", "rejected", None)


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
    def test_the_decision_needs_a_valid_date_and_medium(self, db, client_for, decision, field):
        director = client_for()
        change_id = create(director).json()["id"]
        transition(director, change_id, "analyze")

        response = transition(director, change_id, "approve", **decision)

        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "invalid_field"
        assert response.json()["detail"]["field"] == field
        assert changes(db) == [("analyzed", 2)]
        assert audit_trail(db)[-1] == ("change_request", "approve", "rejected", 2)

    def test_an_invalid_form_is_422_and_audited(self, db, client_for):
        impact = {**FORM["impact"], "regulation": {"applies": True, "description": ""}}

        response = create(client_for(), {**FORM, "impact": impact})

        assert response.status_code == 422
        assert response.json()["detail"]["field"] == "impact.regulation"
        assert db.change_requests == {}
        assert audit_trail(db) == [("change_request", "create", "rejected", None)]

    def test_a_deliverable_of_another_project_is_refused(self, db, client_for):
        director = client_for()
        foreign = a_deliverable(director, OTHER_CODE)

        response = create(director, {**FORM, "affected_documents": [foreign]})

        assert response.status_code == 422
        assert response.json()["detail"]["field"] == "affected_documents"
        assert db.change_requests == {}

    def test_an_invalid_transition_is_409_and_audited(self, db, client_for):
        director = client_for()
        change_id = create(director).json()["id"]

        response = decide(director, change_id, "approve")

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "invalid_transition"
        assert audit_trail(db) == [
            ("change_request", "create", "ok", 1),
            ("change_request", "approve", "rejected", 1),
        ]

    def test_unknown_project_is_404(self, db, client_for):
        response = client_for().get("/api/projects/PRY-2026-999/change-requests")

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "project_not_found"

    @pytest.mark.parametrize("change_id", [UNKNOWN, "change-request-1"])
    def test_unknown_change_is_404_and_not_audited(self, db, client_for, change_id):
        client = client_for()

        edited = client.patch(f"{URL}/{change_id}", json={"cause": "x"})
        moved = transition(client, change_id, "analyze")

        assert edited.status_code == moved.status_code == 404
        assert edited.json()["detail"]["code"] == "change_request_not_found"
        assert audit_trail(db) == []

    def test_a_change_of_another_project_is_404(self, db, client_for):
        client = client_for()
        change_id = create(client).json()["id"]

        response = client.patch(
            f"/api/projects/{OTHER_CODE}/change-requests/{change_id}", json={"cause": "x"}
        )

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "change_request_not_found"

    def test_a_failed_edit_keeps_the_previous_content(self, db, client_for):
        client = client_for()
        change_id = create(client).json()["id"]

        response = client.patch(f"{URL}/{change_id}", json={"origin": " "})

        assert response.status_code == 422
        assert client.get(URL).json()[0]["origin"] == FORM["origin"]

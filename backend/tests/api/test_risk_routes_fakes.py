"""RGB-39 risk and decision routes over the in-memory repositories: issues, proposals from
alerts, permissions by role (AUTH_MODE=dev: the functions in the project come from the studio
role), validation errors and the audit trail of rejections, with no database.

The risk that becomes an issue and the chain of decisions end to end against Postgres, the owner
from another study and RLS between studies stay in `test_risk_routes_postgres.py`.
"""

import pytest

from backend.tests.support.fake_app import STUDY_A, STUDY_B, USER, fake_client
from backend.tests.support.in_memory import FakeDatabase

CODE = "PRY-2026-001"
RISKS = f"/api/projects/{CODE}/risks"
DECISIONS = f"/api/projects/{CODE}/decisions"
DESCRIPTION = "Retraso en la licencia municipal (sample)"
SUMMARY = "El cliente elige fachada ventilada (sample)"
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
def owner(db):
    return db.add_member(STUDY_A)


@pytest.fixture
def old_building(db):
    """Saved technical data that raise the `pre_1980_building` alert."""
    db.add_technical_datum(db.project_by_code(STUDY_A, CODE).id, "year", "1960")


@pytest.fixture
def client_for(db):
    def make(study_id=STUDY_A, role="project_director"):
        return fake_client(db, dev_study_id=study_id, dev_role=role, dev_user_id=USER)

    return make


def audit_trail(db, entity):
    return [(e.action, e.outcome.value) for e in db.audit_events if e.entity == entity]


def a_risk(owner_id, **changes):
    return {
        "kind": "risk",
        "description": DESCRIPTION,
        "impact": "high",
        "owner_id": owner_id,
        "response": "Pedir cita previa (sample)",
        "review_on": "2027-01-15",
        **changes,
    }


def transition(client, risk_id, action, reason=None):
    body = {"action": action} if reason is None else {"action": action, "reason": reason}
    return client.post(f"{RISKS}/{risk_id}/transitions", json=body)


class TestRisks:
    def test_an_issue_is_recorded_directly(self, db, client_for, owner):
        response = client_for().post(RISKS, json=a_risk(owner, kind="issue"))

        assert response.status_code == 201
        assert response.json()["permissions"]["actions"] == ["close"]

    def test_an_invalid_transition_is_409_and_audited(self, db, client_for, owner):
        client = client_for()
        risk = client.post(RISKS, json=a_risk(owner)).json()

        response = transition(client, risk["id"], "accept")

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "invalid_transition"
        assert audit_trail(db, "risk") == [("create", "ok"), ("accept", "rejected")]

    def test_unknown_risk_is_404(self, db, client_for):
        response = client_for().patch(
            f"{RISKS}/00000000-0000-0000-0000-000000000000", json={"impact": "low"}
        )

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "risk_not_found"


class TestProposalsFromAlerts:
    def test_a_person_accepts_a_proposed_risk_after_giving_it_an_owner(
        self, db, client_for, owner, old_building
    ):
        editor = client_for()

        proposed = editor.post(f"{RISKS}/from-alert", json={"alert_code": "pre_1980_building"})
        assert proposed.status_code == 201
        risk = proposed.json()
        assert (risk["status"], risk["origin_alert"], risk["owner_id"]) == (
            "proposed",
            "pre_1980_building",
            None,
        )
        assert risk["permissions"]["actions"] == ["accept", "dismiss"]

        again = editor.post(f"{RISKS}/from-alert", json={"alert_code": "pre_1980_building"})
        assert again.status_code == 409
        assert again.json()["detail"]["code"] == "alert_already_proposed"

        without_owner = transition(editor, risk["id"], "accept")
        assert without_owner.status_code == 422
        assert without_owner.json()["detail"]["field"] == "owner_id"

        assert editor.patch(f"{RISKS}/{risk['id']}", json={"owner_id": owner}).status_code == 200
        accepted = transition(editor, risk["id"], "accept")
        assert accepted.status_code == 200
        assert accepted.json()["status"] == "open"

        assert audit_trail(db, "risk") == [
            ("propose", "ok"),
            ("propose", "rejected"),
            ("accept", "rejected"),
            ("update", "ok"),
            ("accept", "ok"),
        ]

    def test_a_dismissal_needs_a_reason_and_the_alert_can_be_proposed_again(
        self, db, client_for, old_building
    ):
        editor = client_for()
        risk = editor.post(f"{RISKS}/from-alert", json={"alert_code": "pre_1980_building"}).json()

        without_reason = transition(editor, risk["id"], "dismiss")
        assert without_reason.status_code == 422
        assert without_reason.json()["detail"]["field"] == "reason"

        dismissed = transition(editor, risk["id"], "dismiss", "Ya rehabilitado (sample)")
        assert dismissed.status_code == 200
        assert (dismissed.json()["status"], dismissed.json()["dismissal_reason"]) == (
            "dismissed",
            "Ya rehabilitado (sample)",
        )

        again = editor.post(f"{RISKS}/from-alert", json={"alert_code": "pre_1980_building"})
        assert again.status_code == 201

    def test_an_alert_that_is_not_active_is_422(self, db, client_for):
        response = client_for().post(f"{RISKS}/from-alert", json={"alert_code": "steep_slope"})

        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "unknown_alert"
        assert db.risks == {}
        assert audit_trail(db, "risk") == [("propose", "rejected")]

    def test_proposing_never_opens_the_risk(self, db, client_for, old_building):
        client_for().post(f"{RISKS}/from-alert", json={"alert_code": "pre_1980_building"})

        assert [r.status.value for r in db.risks.values()] == ["proposed"]


class TestPermissions:
    @pytest.mark.parametrize("role", ["partner", "director", "project_director", "architect"])
    def test_the_team_writes(self, db, client_for, owner, role):
        assert client_for(role=role).post(RISKS, json=a_risk(owner)).status_code == 201

    def test_without_edition_nothing_is_written_and_it_is_audited(
        self, db, client_for, owner, old_building
    ):
        editor = client_for()
        proposed = editor.post(
            f"{RISKS}/from-alert", json={"alert_code": "pre_1980_building"}
        ).json()
        editor.patch(f"{RISKS}/{proposed['id']}", json={"owner_id": owner})
        reader = client_for(role="administration")

        responses = [
            reader.post(RISKS, json=a_risk(owner)),
            reader.post(f"{RISKS}/from-alert", json={"alert_code": "pre_1980_building"}),
            reader.patch(f"{RISKS}/{proposed['id']}", json={"impact": "low"}),
            transition(reader, proposed["id"], "accept"),
            transition(reader, proposed["id"], "dismiss", "No (sample)"),
            reader.post(
                DECISIONS,
                json={"summary": SUMMARY, "decided_by": "Cliente", "decided_on": "2026-12-01"},
            ),
        ]

        assert [r.status_code for r in responses] == [403] * 6
        assert all(r.json()["detail"]["code"] == "forbidden" for r in responses)
        assert responses[0].json()["detail"]["allowed"] == EDITORS
        assert [r.status.value for r in db.risks.values()] == ["proposed"]
        assert db.decisions == {}
        assert audit_trail(db, "risk")[-5:] == [
            ("create", "rejected"),
            ("propose", "rejected"),
            ("update", "rejected"),
            ("accept", "rejected"),
            ("dismiss", "rejected"),
        ]
        assert audit_trail(db, "decision") == [("create", "rejected")]

    def test_the_rest_only_reads(self, db, client_for, owner):
        client_for().post(RISKS, json=a_risk(owner))

        response = client_for(role="administration").get(RISKS)

        assert response.status_code == 200
        assert response.json()[0]["permissions"] == {"can_edit": False, "actions": []}


class TestDecisions:
    def test_a_decision_cannot_be_edited_nor_deleted(self, db, client_for):
        editor = client_for()
        decision = editor.post(
            DECISIONS,
            json={"summary": SUMMARY, "decided_by": "Cliente", "decided_on": "2026-12-01"},
        ).json()

        assert editor.patch(f"{DECISIONS}/{decision['id']}", json={"summary": "x"}).status_code in (
            404,
            405,
        )
        assert editor.delete(f"{DECISIONS}/{decision['id']}").status_code in (404, 405)
        assert [d.summary for d in db.decisions.values()] == [SUMMARY]

    def test_an_invalid_decision_is_422_and_audited(self, db, client_for):
        response = client_for().post(
            DECISIONS, json={"summary": " ", "decided_by": "Cliente", "decided_on": "2026-12-01"}
        )

        assert response.status_code == 422
        assert response.json()["detail"]["field"] == "summary"
        assert audit_trail(db, "decision") == [("create", "rejected")]

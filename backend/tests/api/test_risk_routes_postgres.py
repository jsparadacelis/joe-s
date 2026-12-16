"""RGB-39 against real Postgres: risks, issues, proposals from alerts and decisions over HTTP,
with permissions by role (AUTH_MODE=dev: the functions in the project come from the studio
role), RLS and the audit trail of every change and rejection.
"""

import psycopg
import pytest
from fastapi.testclient import TestClient

from backend.app.api.dependencies import get_settings
from backend.app.api.main import create_app
from backend.app.shared.config import Settings
from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
CODE = "PRY-2026-001"
RISKS = f"/api/projects/{CODE}/risks"
DECISIONS = f"/api/projects/{CODE}/decisions"
USER = "demo-user"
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
def url(schema_url):
    url, _ = schema_url
    apply_migrations(url, MIGRATIONS_DIR)
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO studies (id, name) VALUES (%s, 'A (sample)'), (%s, 'B (sample)')",
            (STUDY_A, STUDY_B),
        )
        admin.execute(
            "INSERT INTO projects (study_id, code, name, current_phase) VALUES "
            "(%s, %s, 'House (sample)', 4)",
            (STUDY_A, CODE),
        )
    return url


def rows(url, sql, params=()):
    with psycopg.connect(url, autocommit=True) as admin:
        return admin.execute(sql, params).fetchall()


@pytest.fixture
def owner(url):
    ((member_id,),) = rows(
        url,
        "INSERT INTO study_members (study_id, email, role, status, invited_by) "
        "VALUES (%s, 'owner@example.test', 'architect', 'active', 'seed') RETURNING id::text",
        (STUDY_A,),
    )
    return member_id


@pytest.fixture
def foreign_owner(url):
    ((member_id,),) = rows(
        url,
        "INSERT INTO study_members (study_id, email, role, status, invited_by) "
        "VALUES (%s, 'foreign@example.test', 'architect', 'active', 'seed') RETURNING id::text",
        (STUDY_B,),
    )
    return member_id


@pytest.fixture
def old_building(url):
    """Saved technical data that raise the `pre_1980_building` alert."""
    rows(
        url,
        "INSERT INTO technical_data (study_id, project_id, field_id, value, source) "
        "SELECT study_id, id, 'year', '1960', 'manual' FROM projects WHERE code = %s "
        "RETURNING field_id",
        (CODE,),
    )


@pytest.fixture
def client_for():
    def make(url, study_id=STUDY_A, role="project_director"):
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


def audit_trail(url, entity):
    return [
        (row[0], row[1])
        for row in rows(
            url,
            "SELECT action, outcome FROM audit_events WHERE entity = %s ORDER BY created_at, id",
            (entity,),
        )
    ]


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
    def test_a_risk_occurs_and_becomes_a_linked_issue(self, url, client_for, owner):
        editor = client_for(url)

        created = editor.post(RISKS, json=a_risk(owner))
        assert created.status_code == 201
        risk = created.json()
        assert (risk["kind"], risk["status"], risk["version"], risk["owner_id"]) == (
            "risk",
            "open",
            1,
            owner,
        )
        assert risk["permissions"] == {"can_edit": True, "actions": ["close", "occur"]}

        edited = editor.patch(f"{RISKS}/{risk['id']}", json={"impact": "medium"})
        assert edited.status_code == 200
        assert (edited.json()["impact"], edited.json()["version"]) == ("medium", 2)

        occurred = transition(editor, risk["id"], "occur")
        assert occurred.status_code == 200
        assert occurred.json()["status"] == "closed"
        issue_id = occurred.json()["issue_id"]
        assert issue_id

        listed = editor.get(RISKS).json()
        assert [(r["id"], r["kind"], r["status"]) for r in listed] == [
            (risk["id"], "risk", "closed"),
            (issue_id, "issue", "open"),
        ]
        assert listed[1]["from_risk_id"] == risk["id"]
        assert (listed[1]["impact"], listed[1]["owner_id"]) == ("medium", owner)

        locked = editor.patch(f"{RISKS}/{risk['id']}", json={"impact": "low"})
        assert locked.status_code == 409
        assert locked.json()["detail"]["code"] == "risk_locked"

        assert transition(editor, issue_id, "close").json()["status"] == "closed"
        assert audit_trail(url, "risk") == [
            ("create", "ok"),
            ("update", "ok"),
            ("occur", "ok"),
            ("create", "ok"),
            ("update", "rejected"),
            ("close", "ok"),
        ]
        assert rows(url, "SELECT DISTINCT user_id FROM audit_events") == [(USER,)]
        assert rows(url, "SELECT version FROM audit_events WHERE action = 'occur'") == [(3,)]

    def test_an_issue_is_recorded_directly(self, url, client_for, owner):
        response = client_for(url).post(RISKS, json=a_risk(owner, kind="issue"))

        assert response.status_code == 201
        assert response.json()["permissions"]["actions"] == ["close"]

    def test_the_owner_must_belong_to_the_study(self, url, client_for, foreign_owner):
        response = client_for(url).post(RISKS, json=a_risk(foreign_owner))

        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "invalid_field"
        assert response.json()["detail"]["field"] == "owner_id"
        assert rows(url, "SELECT count(*) FROM risks") == [(0,)]
        assert audit_trail(url, "risk") == [("create", "rejected")]

    def test_an_invalid_transition_is_409_and_audited(self, url, client_for, owner):
        client = client_for(url)
        risk = client.post(RISKS, json=a_risk(owner)).json()

        response = transition(client, risk["id"], "accept")

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "invalid_transition"
        assert audit_trail(url, "risk") == [("create", "ok"), ("accept", "rejected")]

    def test_unknown_risk_is_404(self, url, client_for):
        response = client_for(url).patch(
            f"{RISKS}/00000000-0000-0000-0000-000000000000", json={"impact": "low"}
        )

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "risk_not_found"


class TestProposalsFromAlerts:
    def test_a_person_accepts_a_proposed_risk_after_giving_it_an_owner(
        self, url, client_for, owner, old_building
    ):
        editor = client_for(url)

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

        assert audit_trail(url, "risk") == [
            ("propose", "ok"),
            ("propose", "rejected"),
            ("accept", "rejected"),
            ("update", "ok"),
            ("accept", "ok"),
        ]

    def test_a_dismissal_needs_a_reason_and_the_alert_can_be_proposed_again(
        self, url, client_for, old_building
    ):
        editor = client_for(url)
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

    def test_an_alert_that_is_not_active_is_422(self, url, client_for):
        response = client_for(url).post(f"{RISKS}/from-alert", json={"alert_code": "steep_slope"})

        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "unknown_alert"
        assert rows(url, "SELECT count(*) FROM risks") == [(0,)]
        assert audit_trail(url, "risk") == [("propose", "rejected")]

    def test_proposing_never_opens_the_risk(self, url, client_for, old_building):
        client_for(url).post(f"{RISKS}/from-alert", json={"alert_code": "pre_1980_building"})

        assert rows(url, "SELECT status FROM risks") == [("proposed",)]


class TestPermissions:
    @pytest.mark.parametrize("role", ["partner", "director", "project_director", "architect"])
    def test_the_team_writes(self, url, client_for, owner, role):
        assert client_for(url, role=role).post(RISKS, json=a_risk(owner)).status_code == 201

    def test_without_edition_nothing_is_written_and_it_is_audited(
        self, url, client_for, owner, old_building
    ):
        editor = client_for(url)
        proposed = editor.post(
            f"{RISKS}/from-alert", json={"alert_code": "pre_1980_building"}
        ).json()
        editor.patch(f"{RISKS}/{proposed['id']}", json={"owner_id": owner})
        reader = client_for(url, role="administration")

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
        assert rows(url, "SELECT status FROM risks") == [("proposed",)]
        assert rows(url, "SELECT count(*) FROM decisions") == [(0,)]
        assert audit_trail(url, "risk")[-5:] == [
            ("create", "rejected"),
            ("propose", "rejected"),
            ("update", "rejected"),
            ("accept", "rejected"),
            ("dismiss", "rejected"),
        ]
        assert audit_trail(url, "decision") == [("create", "rejected")]

    def test_the_rest_only_reads(self, url, client_for, owner):
        client_for(url).post(RISKS, json=a_risk(owner))

        response = client_for(url, role="administration").get(RISKS)

        assert response.status_code == 200
        assert response.json()[0]["permissions"] == {"can_edit": False, "actions": []}


class TestDecisions:
    def test_a_decision_is_replaced_by_recording_another(self, url, client_for):
        editor = client_for(url)
        data = {"summary": SUMMARY, "decided_by": "Cliente (sample)", "decided_on": "2026-12-01"}

        first = editor.post(DECISIONS, json=data)
        assert first.status_code == 201
        first_id = first.json()["id"]
        assert (first.json()["recorded_by"], first.json()["supersedes"]) == (USER, None)

        second = editor.post(
            DECISIONS,
            json={**data, "summary": "Fachada de ladrillo (sample)", "supersedes": first_id},
        )
        assert second.status_code == 201
        assert second.json()["supersedes"] == first_id

        twice = editor.post(DECISIONS, json={**data, "supersedes": first_id})
        assert twice.status_code == 409
        assert twice.json()["detail"]["code"] == "decision_already_superseded"

        listed = editor.get(DECISIONS).json()
        assert [(d["id"], d["superseded_by"], d["permissions"]) for d in listed] == [
            (first_id, second.json()["id"], {"can_supersede": False}),
            (second.json()["id"], None, {"can_supersede": True}),
        ]
        assert rows(url, "SELECT summary FROM decisions ORDER BY created_at") == [
            (SUMMARY,),
            ("Fachada de ladrillo (sample)",),
        ]
        assert audit_trail(url, "decision") == [
            ("create", "ok"),
            ("supersede", "ok"),
            ("supersede", "rejected"),
        ]

    def test_a_decision_cannot_be_edited_nor_deleted(self, url, client_for):
        editor = client_for(url)
        decision = editor.post(
            DECISIONS,
            json={"summary": SUMMARY, "decided_by": "Cliente", "decided_on": "2026-12-01"},
        ).json()

        assert editor.patch(f"{DECISIONS}/{decision['id']}", json={"summary": "x"}).status_code in (
            404,
            405,
        )
        assert editor.delete(f"{DECISIONS}/{decision['id']}").status_code in (404, 405)
        assert rows(url, "SELECT summary FROM decisions") == [(SUMMARY,)]

    def test_an_invalid_decision_is_422_and_audited(self, url, client_for):
        response = client_for(url).post(
            DECISIONS, json={"summary": " ", "decided_by": "Cliente", "decided_on": "2026-12-01"}
        )

        assert response.status_code == 422
        assert response.json()["detail"]["field"] == "summary"
        assert audit_trail(url, "decision") == [("create", "rejected")]


class TestIsolation:
    def test_another_study_gets_404_and_changes_nothing(self, url, client_for, owner):
        client_for(url).post(RISKS, json=a_risk(owner))
        outsider = client_for(url, study_id=STUDY_B)

        assert outsider.get(RISKS).status_code == 404
        assert outsider.post(RISKS, json=a_risk(owner)).status_code == 404
        assert outsider.get(DECISIONS).status_code == 404
        assert (
            outsider.post(
                DECISIONS,
                json={"summary": SUMMARY, "decided_by": "Cliente", "decided_on": "2026-12-01"},
            ).status_code
            == 404
        )
        assert rows(url, "SELECT count(*) FROM risks") == [(1,)]
        assert rows(url, "SELECT count(*) FROM decisions") == [(0,)]

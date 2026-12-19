"""RGB-16 start and plan routes over the in-memory repositories: authority, frozen scoring and
plan, audit of rejections, validations and settings, with no database.

The end-to-end start against Postgres, RLS between studies and the database-level immutability
of the confirmed plan stay in `test_start_routes_postgres.py`.
"""

from copy import deepcopy
from datetime import datetime, timezone

import pytest

from backend.app.opportunity.domain.plan import ProjectType, Scale
from backend.app.opportunity.domain.project_plan import ConfirmedPlan
from backend.tests.support.fake_app import STUDY_A, STUDY_B, fake_client
from backend.tests.support.fake_opportunity import add_opportunity
from backend.tests.support.in_memory import FakeDatabase

CODE = "PRY-2026-001"
WEEKS = [2, 2, 4, 5, 8, 40, 4]
KEYS = ["client_fit", "location", "typology", "budget", "timeline", "source", "probability"]
BODY = {"scale": "medium", "weeks": WEEKS}


@pytest.fixture
def db():
    database = FakeDatabase()
    database.add_study(STUDY_A, "A (sample)")
    database.add_study(STUDY_B, "B (sample)")
    add_opportunity(database, STUDY_A, CODE, phase=0)
    return database


@pytest.fixture
def client_for(db):
    def make(study_id=STUDY_A, role="partner"):
        return fake_client(db, dev_study_id=study_id, dev_role=role)

    return make


def score(client, value=3):
    response = client.post(
        f"/api/projects/{CODE}/scoring", json={"ratings": {k: value for k in KEYS}}
    )
    assert response.status_code == 201
    return response.json()


def start(client, body=BODY):
    return client.post(f"/api/projects/{CODE}/start", json=body)


def audit_rows(db):
    return [
        (e.entity, e.entity_id, e.action, e.outcome.value, e.new_value) for e in db.audit_events
    ]


def nothing_changed(db):
    project = db.project_by_code(STUDY_A, CODE)
    assert project.current_phase == 0
    assert db.project_plans == {}
    assert db.frozen_versions == []
    assert db.promotions == []


def test_start_promotes_to_phase_1_and_freezes_scoring_and_plan(db, client_for):
    client = client_for()
    score(client)

    response = start(client)

    assert response.status_code == 200
    assert response.json() == {
        "code": CODE,
        "action": "promote",
        "previous_phase": 0,
        "current_phase": 1,
        "frozen_version": 1,
        "plan": {
            "project_type": "industrial",
            "scale": "medium",
            "weeks_by_phase": {"1": 2, "2": 2, "3": 4, "4": 5, "5": 8, "6": 40, "7": 4},
            "total": 65,
        },
    }
    project = db.project_by_code(STUDY_A, CODE)
    assert project.current_phase == 1
    ((frozen,),) = [db.frozen_of(project.id, 0)]
    content = frozen.content
    assert content["plan"]["weeks"] == WEEKS
    assert content["scoring"]["score"] == 60.0
    assert content["scoring"]["version"] == 1


def test_get_plan_is_404_before_starting_and_200_after(client_for):
    client = client_for()
    score(client)

    before = client.get(f"/api/projects/{CODE}/plan")
    start(client)
    after = client.get(f"/api/projects/{CODE}/plan")

    assert before.status_code == 404
    assert before.json()["detail"]["code"] == "plan_not_found"
    assert after.status_code == 200
    body = after.json()
    assert body["project_type"] == "industrial"
    assert body["scale"] == "medium"
    assert body["total"] == 65
    assert body["weeks_by_phase"]["6"] == 40
    assert body["confirmed_by"] == "sample-user"
    assert body["confirmed_at"].endswith("Z")


def test_get_plan_of_an_unknown_project_is_404(client_for):
    client = client_for()
    score(client)
    start(client)

    unknown = client.get("/api/projects/PRY-2026-999/plan")

    assert unknown.status_code == 404
    assert unknown.json()["detail"]["code"] == "project_not_found"


def test_start_of_an_unknown_project_is_404_and_not_audited(db, client_for):
    response = client_for().post("/api/projects/PRY-2026-999/start", json=BODY)

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "project_not_found"
    assert audit_rows(db) == []


@pytest.mark.parametrize("role", ["partner", "director"])
def test_partner_and_director_can_start(client_for, role):
    score(client_for())

    assert start(client_for(role=role)).status_code == 200


@pytest.mark.parametrize(
    "role", ["project_director", "technical_lead", "architect", "site_collaborator"]
)
def test_other_roles_get_403_and_leave_only_an_audited_rejection(db, client_for, role):
    score(client_for())
    audited_before = len(audit_rows(db))

    response = start(client_for(role=role))

    assert response.status_code == 403
    detail = response.json()["detail"]
    assert detail["code"] == "no_authority"
    assert detail["allowed"] == ["Socio", "Director"]
    nothing_changed(db)
    assert db.exit_deliverables == {}
    assert audit_rows(db)[audited_before:] == [
        ("project", CODE, "start", "rejected", {"error": "no_authority"})
    ]


@pytest.mark.parametrize("role", ["project_director", "architect", "site_collaborator"])
def test_only_partner_or_director_can_discard_with_a_reason(db, client_for, role):
    response = client_for(role=role).post(
        f"/api/projects/{CODE}/do-not-pursue", json={"reason": "Out of scope (sample)"}
    )

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "no_authority"
    assert db.promotions == []


@pytest.mark.parametrize("role", ["partner", "director"])
def test_partner_and_director_can_discard_with_a_reason(db, client_for, role):
    response = client_for(role=role).post(
        f"/api/projects/{CODE}/do-not-pursue", json={"reason": "Out of scope (sample)"}
    )

    assert response.status_code == 200
    assert [(promotion.action.value, promotion.reason) for promotion in db.promotions] == [
        ("do_not_pursue", "Out of scope (sample)")
    ]


def test_without_a_saved_scoring_it_is_422_and_audited(db, client_for):
    response = start(client_for())

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert detail["code"] == "incomplete_deliverable"
    assert detail["missing"] == ["scoring"]
    nothing_changed(db)
    assert audit_rows(db) == [
        ("project", CODE, "start", "rejected", {"error": "incomplete_deliverable"})
    ]


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"scale": "huge", "weeks": WEEKS}, "invalid_scale"),
        ({"scale": 2, "weeks": WEEKS}, "invalid_scale"),
        ({"scale": None, "weeks": WEEKS}, "invalid_scale"),
        ({"scale": "medium", "weeks": WEEKS[:6]}, "invalid_weeks"),
        ({"scale": "medium", "weeks": [0] + WEEKS[1:]}, "invalid_weeks"),
        ({"scale": "medium", "weeks": [521] + WEEKS[1:]}, "invalid_weeks"),
        ({"scale": "medium", "weeks": [2.5] + WEEKS[1:]}, "invalid_weeks"),
        ({"scale": "medium", "weeks": "2245840"}, "invalid_weeks"),
        ({"scale": "medium", "weeks": None}, "invalid_weeks"),
    ],
)
def test_invalid_scale_or_weeks_are_422_audited_and_store_nothing(db, client_for, body, code):
    client = client_for()
    score(client)
    audited_before = len(audit_rows(db))

    response = start(client, body)

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == code
    assert response.json()["detail"]["message"]
    nothing_changed(db)
    assert audit_rows(db)[audited_before:] == [
        ("project", CODE, "start", "rejected", {"error": code})
    ]


@pytest.mark.parametrize("body", [{}, {"scale": "medium"}, {"weeks": WEEKS}, [1], None])
def test_a_malformed_body_is_invalid_request(db, client_for, body):
    client = client_for()
    score(client)

    response = start(client, body)

    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "invalid_request"
    nothing_changed(db)


def test_the_limits_1_and_520_weeks_are_accepted(client_for):
    client = client_for()
    score(client)

    response = start(client, {"scale": "small", "weeks": [1, 520, 1, 520, 1, 520, 1]})

    assert response.status_code == 200
    assert response.json()["plan"]["total"] == 1564


def test_a_second_start_is_409(db, client_for):
    client = client_for()
    score(client)
    start(client)
    audited_before = len(audit_rows(db))

    response = start(client)

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "project_not_in_opportunity_phase"
    project = db.project_by_code(STUDY_A, CODE)
    assert len(db.project_plans) == 1
    assert len(db.frozen_of(project.id, 0)) == 1
    assert audit_rows(db)[audited_before:] == [
        ("project", CODE, "start", "rejected", {"error": "project_not_in_opportunity_phase"})
    ]


def test_a_project_that_already_has_a_plan_is_409(db, client_for):
    client = client_for()
    score(client)
    project = db.project_by_code(STUDY_A, CODE)
    db.project_plans[project.id] = ConfirmedPlan(
        project_code=CODE,
        project_type=ProjectType.INDUSTRIAL,
        scale=Scale.SMALL,
        weeks=tuple(WEEKS),
        confirmed_by="sample-user",
        confirmed_at=datetime.now(timezone.utc),
    )

    response = start(client)

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "plan_already_confirmed"
    assert project.current_phase == 0
    assert audit_rows(db)[-1] == (
        "project",
        CODE,
        "start",
        "rejected",
        {"error": "plan_already_confirmed"},
    )


def test_a_project_not_in_phase_0_is_409(db, client_for):
    client = client_for()
    score(client)
    db.project_by_code(STUDY_A, CODE).current_phase = 2

    response = start(client)

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "project_not_in_opportunity_phase"
    assert db.project_plans == {}


def test_start_audits_the_plan_and_the_promotion(db, client_for):
    client = client_for()
    score(client)

    start(client)

    entries = [(e, i, a, o) for e, i, a, o, _ in audit_rows(db)]
    assert ("project_plan", CODE, "confirm", "ok") in entries
    assert ("project", CODE, "promote", "ok") in entries


def test_the_scoring_is_frozen_after_starting(db, client_for):
    client = client_for()
    first = score(client, 3)
    start(client)

    again = client.post(f"/api/projects/{CODE}/scoring", json={"ratings": {k: 5 for k in KEYS}})
    client.put(
        "/api/settings/scoring",
        json={"weights": {k: 2 for k in KEYS}, "threshold": 90},
    )

    assert again.status_code == 409
    assert again.json()["detail"]["code"] == "not_an_opportunity"
    latest = client.get(f"/api/projects/{CODE}/scoring").json()
    assert (latest["version"], latest["score"], latest["threshold"]) == (
        first["version"],
        first["score"],
        60,
    )
    project = db.project_by_code(STUDY_A, CODE)
    assert len(db.scorings[project.id]) == 1


def test_changing_templates_and_weights_afterwards_does_not_alter_what_was_frozen(db, client_for):
    client = client_for()
    score(client)
    start(client)
    project = db.project_by_code(STUDY_A, CODE)
    frozen_before = deepcopy([frozen.content for frozen in db.frozen_versions])
    plan_before = client.get(f"/api/projects/{CODE}/plan").json()

    assert (
        client.put(
            "/api/settings/plan/templates/industrial", json={"weeks": [9, 9, 9, 9, 9, 9, 9]}
        ).status_code
        == 204
    )
    assert (
        client.put("/api/settings/plan/scale-factors/medium", json={"factor": 3}).status_code == 204
    )
    client.put("/api/settings/scoring", json={"weights": {k: 5 for k in KEYS}, "threshold": 99})

    assert [frozen.content for frozen in db.frozen_versions] == frozen_before
    assert client.get(f"/api/projects/{CODE}/plan").json() == plan_before
    assert plan_before["weeks_by_phase"]["6"] == 40
    assert db.frozen_of(project.id, 0)[0].content["plan"]["weeks"] == WEEKS

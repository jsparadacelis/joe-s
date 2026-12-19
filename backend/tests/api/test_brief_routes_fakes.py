"""RGB-32 brief routes over the in-memory repositories: HTTP contract, validations, permissions,
promotion and audit, with no database. The end-to-end happy paths, RLS, immutability and
concurrency with Postgres stay in `test_brief_routes_postgres.py`."""

from datetime import datetime, timezone

import pytest

from backend.app.technical_data.domain.catalog import Source
from backend.tests.support.fake_app import STUDY_A, STUDY_B, USER, fake_client
from backend.tests.support.in_memory import FakeDatabase

CODE = "PRY-2026-001"
URL = f"/api/projects/{CODE}/brief"
PROMOTE = f"{URL}/promote"
REFERENCE = "0000000AA0000A0000AA"
QUERIED_AT = datetime(2026, 11, 1, 9, 0, tzinfo=timezone.utc)
BRIEF = {
    "needs": "Needs (sample)",
    "program": "Program (sample)",
    "constraints": "Constraints (sample)",
    "target_budget": 250000,
    "deadline": "2027-06-30",
    "topographic_survey": "Survey (sample)",
    "alignment": "Alignment (sample)",
    "client_approval": "email",
}


@pytest.fixture
def db():
    database = FakeDatabase()
    database.add_study(STUDY_A, "A (sample)")
    database.add_study(STUDY_B, "B (sample)")
    return database


@pytest.fixture
def base_db(db):
    db.add_project(STUDY_A, CODE, phase=2, name="House (sample)")
    return db


def seed(db, *, phase=2, brief=None, data=True):
    project = db.project_by_code(STUDY_A, CODE)
    if project is None:
        project = db.add_project(STUDY_A, CODE, phase=phase, name="House (sample)")
    else:
        project.current_phase = phase
    if brief is not None:
        db.set_brief(project.id, brief)
    if data:
        db.add_technical_datum(
            project.id,
            "address",
            "Street 1 (edited)",
            source=Source.CATASTRO,
            original="Street 1",
            verified=True,
        )
        db.add_technical_datum(project.id, "year", "1990", source=Source.MANUAL)
        db.set_query(project.id, REFERENCE, QUERIED_AT)
    return project


@pytest.fixture
def seeded(base_db):
    seed(base_db, brief=dict(BRIEF))
    return base_db


@pytest.fixture
def empty(base_db):
    seed(base_db, brief=None, data=False)
    return base_db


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


def project_of(db):
    return db.project_by_code(STUDY_A, CODE)


def audit_rows(db):
    return [
        (e.entity, e.action, e.outcome.value, e.old_value, e.new_value, e.version)
        for e in db.audit_events
    ]


class TestGet:
    def test_an_empty_brief_is_all_empty_and_pending(self, empty, client_for):
        body = client_for().get(URL).json()

        assert body["fields"]["needs"] is None
        assert body["fields"]["client_approval"] == "pending"
        assert body["completeness"]["missing"] == [
            "Necesidades",
            "Programa",
            "Condicionantes",
            "Presupuesto objetivo",
            "Plazo",
        ]
        assert body["completeness"]["technical_data_obtained"] is False
        assert body["permissions"] == {"can_edit": True, "can_promote": False}

    def test_the_project_director_can_edit_and_promote(self, seeded, client_for):
        assert client_for().get(URL).json()["permissions"] == {
            "can_edit": True,
            "can_promote": True,
        }

    @pytest.mark.parametrize(
        "role", ["partner", "director", "architect", "technical_lead", "site_collaborator"]
    )
    def test_the_rest_can_read_but_nothing_else(self, seeded, client_for, role):
        response = client_for(role=role).get(URL)

        assert response.status_code == 200
        assert response.json()["fields"] == BRIEF
        assert response.json()["permissions"] == {"can_edit": False, "can_promote": False}

    @pytest.mark.parametrize("phase", [0, 1])
    def test_before_phase_2_there_is_no_brief(self, base_db, client_for, phase):
        seed(base_db, phase=phase)

        response = client_for().get(URL)

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "brief_not_found"

    def test_unknown_project(self, seeded, client_for):
        response = client_for().get("/api/projects/PRY-2026-999/brief")

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "project_not_found"


class TestPut:
    def test_edits_merge_and_null_deletes(self, seeded, client_for):
        client = client_for()

        body = client.put(
            URL, json={"fields": {"alignment": None, "program": "New program (sample)"}}
        ).json()

        assert body["fields"]["alignment"] is None
        assert body["fields"]["program"] == "New program (sample)"
        assert body["fields"]["needs"] == "Needs (sample)"

    def test_the_completing_edit_enables_promotion(self, base_db, client_for):
        seed(base_db, brief={k: v for k, v in BRIEF.items() if k != "client_approval"})
        client = client_for()
        assert client.get(URL).json()["permissions"]["can_promote"] is False

        body = client.put(URL, json={"fields": {"client_approval": "signed"}}).json()

        assert body["permissions"] == {"can_edit": True, "can_promote": True}

    def test_the_edit_is_audited(self, seeded, client_for):
        client_for().put(URL, json={"fields": {"needs": "Changed (sample)"}})

        assert audit_rows(seeded) == [
            (
                "project_brief",
                "update",
                "ok",
                {"needs": "Needs (sample)"},
                {"needs": "Changed (sample)"},
                None,
            )
        ]

    def test_it_never_changes_the_phase(self, seeded, client_for):
        client_for().put(URL, json={"fields": {"client_approval": "signed"}})

        assert project_of(seeded).current_phase == 2
        assert seeded.frozen_of(project_of(seeded).id, 2) == []

    @pytest.mark.parametrize("role", ["partner", "director", "architect", "technical_lead"])
    def test_without_authority_is_403_audited_and_saves_nothing(self, seeded, client_for, role):
        response = client_for(role=role).put(URL, json={"fields": {"needs": "Intruder"}})

        assert response.status_code == 403
        detail = response.json()["detail"]
        assert detail["code"] == "no_authority"
        assert detail["allowed"] == ["Director de proyecto"]
        assert [row.content for row in seeded.exit_deliverables.values()] == [{"brief": BRIEF}]
        assert [(e[0], e[1], e[2], e[4]) for e in audit_rows(seeded)] == [
            ("project_brief", "update", "rejected", {"error": "no_authority"})
        ]

    @pytest.mark.parametrize("phase", [1, 3, 5])
    def test_outside_phase_2_is_409_audited(self, base_db, client_for, phase):
        seed(base_db, phase=phase)

        response = client_for().put(URL, json={"fields": {"needs": "Late"}})

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "brief_not_editable"
        assert [(e[1], e[2], e[3], e[4]) for e in audit_rows(base_db)] == [
            ("update", "rejected", {"phase": phase}, {"error": "brief_not_editable"})
        ]
        assert base_db.exit_deliverables == {}

    @pytest.mark.parametrize(
        ("fields", "code", "field"),
        [
            ({"bogus": "x"}, "unknown_field", "bogus"),
            ({"deadline": "30/06/2027"}, "invalid_field", "deadline"),
            ({"target_budget": "100"}, "invalid_field", "target_budget"),
            ({"target_budget": -1}, "invalid_field", "target_budget"),
            ({"target_budget": 1e12}, "invalid_field", "target_budget"),
            ({"needs": "x" * 2001}, "invalid_field", "needs"),
            ({"needs": "a\u0000b"}, "invalid_field", "needs"),
            ({"needs": 5}, "invalid_field", "needs"),
            ({"client_approval": "verbal"}, "invalid_field", "client_approval"),
        ],
    )
    def test_invalid_input_is_422_audited_and_saves_nothing(
        self, seeded, client_for, fields, code, field
    ):
        response = client_for().put(URL, json={"fields": fields})

        assert response.status_code == 422
        detail = response.json()["detail"]
        assert (detail["code"], detail["field"]) == (code, field)
        assert [row.content for row in seeded.exit_deliverables.values()] == [{"brief": BRIEF}]
        assert [(e[2], e[4]) for e in audit_rows(seeded)] == [("rejected", {"error": code})]

    @pytest.mark.parametrize("body", [{}, {"fields": {}}, {"fields": []}, {"fields": "x"}])
    def test_an_empty_or_malformed_change_is_422_invalid_request(self, seeded, client_for, body):
        response = client_for().put(URL, json=body)

        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "invalid_request"

    def test_the_stored_text_survives_non_ascii_characters(self, seeded, client_for):
        client = client_for()

        client.put(URL, json={"fields": {"needs": "Ñandú — ü 家"}})

        assert client.get(URL).json()["fields"]["needs"] == "Ñandú — ü 家"

    def test_unknown_project_is_404(self, seeded, client_for):
        response = client_for().put("/api/projects/PRY-2026-999/brief", json={"fields": {"a": 1}})

        assert response.status_code == 404


class TestPromote:
    def test_200_with_the_contract(self, seeded, client_for):
        response = client_for().post(PROMOTE)

        assert response.status_code == 200
        body = response.json()
        assert body["code"] == CODE
        assert body["action"] == "promote"
        assert (body["previous_phase"], body["current_phase"], body["frozen_version"]) == (
            2,
            3,
            1,
        )
        assert body["brief"]["phase"] == 3
        assert body["brief"]["frozen_version"] == 1
        assert body["brief"]["fields"] == BRIEF
        assert body["brief"]["permissions"] == {"can_edit": False, "can_promote": False}

    def test_the_project_moves_to_phase_3_and_its_deliverable_opens(self, seeded, client_for):
        client_for().post(PROMOTE)

        project = project_of(seeded)
        assert project.current_phase == 3
        deliveries = [
            (phase, row.complete, row.approved)
            for (pid, phase), row in seeded.exit_deliverables.items()
            if pid == project.id
        ]
        assert sorted(deliveries) == [(2, True, True), (3, False, False)]

    def test_unverified_data_do_not_block(self, seeded, client_for):
        project = project_of(seeded)
        unverified = [
            datum
            for (pid, _), datum in seeded.technical_data.items()
            if pid == project.id and not datum.verified
        ]
        assert len(unverified) == 1

        assert client_for().post(PROMOTE).status_code == 200

    def test_get_afterwards_returns_the_frozen_version_not_a_rebuild(self, seeded, client_for):
        client = client_for()
        promoted = client.post(PROMOTE).json()["brief"]
        project = project_of(seeded)
        for (pid, field_id), datum in seeded.technical_data.items():
            if pid == project.id and field_id == "address":
                seeded.technical_data[(pid, field_id)] = datum.__class__(
                    datum.field_id,
                    "Changed afterwards",
                    datum.source,
                    datum.original,
                    datum.verified,
                )
        seeded.exit_deliverables[(project.id, 2)].content = {}

        body = client.get(URL).json()

        assert body == promoted
        assert body["frozen_version"] == 1
        assert body["phase"] == 3
        assert {d["id"]: d for d in body["technical_data"]["data"]}["address"][
            "value"
        ] == "Street 1 (edited)"

    @pytest.mark.parametrize("role", ["project_director", "partner", "architect"])
    def test_the_frozen_brief_has_no_permissions_for_anyone(self, seeded, client_for, role):
        client_for().post(PROMOTE)

        body = client_for(role=role).get(URL).json()

        assert body["permissions"] == {"can_edit": False, "can_promote": False}

    def test_put_after_promoting_is_409(self, seeded, client_for):
        client = client_for()
        client.post(PROMOTE)

        response = client.put(URL, json={"fields": {"needs": "Late"}})

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "brief_not_editable"

    def test_promoting_twice_is_409(self, seeded, client_for):
        client = client_for()
        client.post(PROMOTE)

        response = client.post(PROMOTE)

        assert response.status_code == 409
        assert len(seeded.frozen_versions) == 1

    def test_audit_has_the_promotion_and_the_freeze(self, seeded, client_for):
        client_for().post(PROMOTE)

        events = audit_rows(seeded)
        assert ("project", "promote", "ok", {"phase": 2}, {"phase": 3}, 1) in events
        assert ("project_brief", "freeze", "ok", {"phase": 2}, {"frozen_version": 1}, 1) in events
        assert len(events) == 2

    def test_the_promotion_is_recorded(self, seeded, client_for):
        client_for().post(PROMOTE)

        assert [
            (
                promotion.action.value,
                promotion.from_phase,
                promotion.to_phase,
                promotion.outcome.value,
            )
            for promotion in seeded.promotions
        ] == [("promote", 2, 3, "ok")]

    def test_a_manual_only_technical_datum_counts_as_obtained(self, base_db, client_for):
        seed(base_db, brief=dict(BRIEF), data=False)
        project = project_of(base_db)
        base_db.add_technical_datum(
            project.id, "address", "Typed by hand (sample)", source=Source.MANUAL
        )

        response = client_for().post(PROMOTE)

        assert response.status_code == 200
        assert response.json()["brief"]["technical_data"]["cadastral_reference"] is None


class TestRejections:
    def test_incomplete_is_422_with_every_blocker_and_nothing_changes(self, empty, client_for):
        response = client_for().post(PROMOTE)

        assert response.status_code == 422
        detail = response.json()["detail"]
        assert detail["code"] == "incomplete_deliverable"
        assert detail["missing"] == [
            "Necesidades",
            "Programa",
            "Condicionantes",
            "Presupuesto objetivo",
            "Plazo",
            "Datos técnicos obtenidos",
            "Aprobación del cliente registrada",
        ]
        assert project_of(empty).current_phase == 2
        assert empty.frozen_of(project_of(empty).id, 2) == []
        assert empty.promotions == []
        assert audit_rows(empty) == [
            (
                "project_brief",
                "promote",
                "rejected",
                {"phase": 2},
                {"error": "incomplete_deliverable"},
                None,
            )
        ]

    def test_a_pending_approval_blocks(self, base_db, client_for):
        seed(base_db, brief={**BRIEF, "client_approval": "pending"})

        response = client_for().post(PROMOTE)

        assert response.status_code == 422
        assert response.json()["detail"]["missing"] == ["Aprobación del cliente registrada"]

    def test_a_missing_required_field_blocks(self, base_db, client_for):
        seed(base_db, brief={k: v for k, v in BRIEF.items() if k != "deadline"})

        response = client_for().post(PROMOTE)

        assert response.status_code == 422
        assert response.json()["detail"]["missing"] == ["Plazo"]

    def test_no_technical_data_blocks_even_with_a_query_on_record(self, base_db, client_for):
        seed(base_db, brief=dict(BRIEF), data=False)
        project = project_of(base_db)
        base_db.set_query(project.id, REFERENCE, QUERIED_AT)

        response = client_for().post(PROMOTE)

        assert response.status_code == 422
        assert response.json()["detail"]["missing"] == ["Datos técnicos obtenidos"]

    @pytest.mark.parametrize(
        "role", ["partner", "director", "architect", "technical_lead", "site_collaborator"]
    )
    def test_only_the_project_director_promotes_403_audited(self, seeded, client_for, role):
        response = client_for(role=role).post(PROMOTE)

        assert response.status_code == 403
        assert response.json()["detail"]["code"] == "no_authority"
        assert response.json()["detail"]["allowed"] == ["Director de proyecto"]
        assert project_of(seeded).current_phase == 2
        assert seeded.frozen_of(project_of(seeded).id, 2) == []
        assert [(e[0], e[1], e[2], e[4]) for e in audit_rows(seeded)] == [
            ("project_brief", "promote", "rejected", {"error": "no_authority"})
        ]

    def test_unknown_project_is_404(self, seeded, client_for):
        response = client_for().post("/api/projects/PRY-2026-999/brief/promote")

        assert response.status_code == 404

    @pytest.mark.parametrize("phase", [0, 1, 3])
    def test_outside_phase_2_is_409(self, base_db, client_for, phase):
        seed(base_db, phase=phase)

        response = client_for().post(PROMOTE)

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "brief_not_editable"

"""RGB-35 preliminary package routes over the in-memory repositories: HTTP contract,
validations, permissions by role, promotion, audit and rejections, with no database.

End-to-end happy paths against Postgres, RLS between studies, immutable frozen versions and
the concurrency races stay in `test_preliminary_routes_postgres.py`.
"""

import pytest

from backend.tests.support.fake_app import STUDY_A, STUDY_B, USER, fake_client
from backend.tests.support.in_memory import FakeDatabase

CODE = "PRY-2026-001"
URL = f"/api/projects/{CODE}/preliminary-package"
PROMOTE = f"{URL}/promote"
PACKAGE = {
    "alternatives": ["Rehabilitation (sample)", "Two-storey extension (sample)"],
    "target_cost": 250000,
    "materiality_links": ["https://example.test/anteproyecto"],
    "client_approval": {"date": "2026-12-01", "registered_by": "someone-before"},
}
EMPTY = {"alternatives": [], "target_cost": None, "materiality_links": [], "client_approval": None}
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
    return database


def seed(db, *, phase=3, package=None):
    project = db.project_by_code(STUDY_A, CODE)
    if project is None:
        project = db.add_project(STUDY_A, CODE, phase=phase, name="House (sample)")
    else:
        project.current_phase = phase
    if phase == 3:
        db.set_deliverable(project.id, 3, content={})
    if package is not None:
        db.set_package(project.id, package)
    return project


@pytest.fixture
def base_db(db):
    seed(db)
    return db


@pytest.fixture
def seeded(base_db):
    seed(base_db, package=dict(PACKAGE))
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


def frozen_of(db):
    return db.frozen_of(project_of(db).id, 3)


def audit_rows(db):
    return [
        (e.entity, e.action, e.outcome.value, e.old_value, e.new_value, e.version)
        for e in db.audit_events
    ]


def stored(db):
    project = project_of(db)
    package = db.preliminary_packages.get(project.id)
    if package is None:
        return []
    approval = package.get("client_approval") or {}
    return [
        (
            package.get("alternatives"),
            package.get("target_cost"),
            package.get("materiality_links"),
            approval.get("date"),
            approval.get("registered_by"),
        )
    ]


class TestGet:
    def test_the_live_package(self, seeded, client_for):
        response = client_for().get(URL)

        assert response.status_code == 200
        body = response.json()
        assert (body["code"], body["phase"], body["frozen_version"]) == (CODE, 3, None)
        assert body["fields"] == PACKAGE
        assert body["completeness"]["complete"] is True
        assert body["permissions"] == {"can_edit": True, "can_promote": True}

    def test_without_a_row_the_package_is_empty_and_lists_every_point(self, base_db, client_for):
        body = client_for().get(URL).json()

        assert body["fields"] == EMPTY
        assert body["completeness"]["missing"] == [
            "Alternativas estudiadas",
            "Coste objetivo",
            "Materialidad e imágenes",
            "Aprobación del cliente",
        ]
        assert body["permissions"] == {"can_edit": True, "can_promote": False}

    @pytest.mark.parametrize(
        "role", ["partner", "director", "technical_lead", "architect", "site_collaborator"]
    )
    def test_editors_without_the_project_director_function_edit_but_do_not_promote(
        self, seeded, client_for, role
    ):
        body = client_for(role=role).get(URL).json()

        assert body["permissions"] == {"can_edit": True, "can_promote": False}

    @pytest.mark.parametrize(
        ("role", "qualifications"),
        [("administration", ()), ("administration", ("licensed_signatory",))],
    )
    def test_the_rest_only_read(self, seeded, client_for, role, qualifications):
        response = client_for(role=role, qualifications=qualifications).get(URL)

        assert response.status_code == 200
        assert response.json()["fields"] == PACKAGE
        assert response.json()["permissions"] == {"can_edit": False, "can_promote": False}

    @pytest.mark.parametrize("phase", [0, 1, 2])
    def test_before_phase_3_there_is_no_package(self, db, client_for, phase):
        seed(db, phase=phase)

        response = client_for().get(URL)

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "package_not_found"

    def test_unknown_project(self, seeded, client_for):
        response = client_for().get("/api/projects/PRY-2026-999/preliminary-package")

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "project_not_found"

    def test_reading_writes_nothing(self, seeded, client_for):
        before = stored(seeded)

        client_for().get(URL)

        assert audit_rows(seeded) == []
        assert stored(seeded) == before


class TestPut:
    def test_saves_and_returns_the_package(self, base_db, client_for):
        client = client_for()

        response = client.put(
            URL,
            json={
                "fields": {
                    "alternatives": ["  Rehabilitation (sample) ", "  "],
                    "target_cost": 1200.5,
                    "materiality_links": [" https://example.test/a "],
                }
            },
        )

        assert response.status_code == 200
        body = response.json()
        assert body["fields"] == {
            "alternatives": ["Rehabilitation (sample)"],
            "target_cost": 1200.5,
            "materiality_links": ["https://example.test/a"],
            "client_approval": None,
        }
        assert body["completeness"]["missing"] == ["Aprobación del cliente"]
        assert body["permissions"] == {"can_edit": True, "can_promote": False}
        assert client.get(URL).json() == body

    def test_the_approval_is_registered_by_the_caller(self, seeded, client_for):
        body = (
            client_for()
            .put(URL, json={"fields": {"client_approval": {"date": "2026-12-05"}}})
            .json()
        )

        assert body["fields"]["client_approval"] == {"date": "2026-12-05", "registered_by": USER}
        assert stored(seeded)[0][3:] == ("2026-12-05", USER)

    def test_the_client_cannot_say_who_registered_the_approval(self, seeded, client_for):
        response = client_for().put(
            URL,
            json={"fields": {"client_approval": {"date": "2026-12-05", "registered_by": "x"}}},
        )

        assert response.status_code == 422
        assert response.json()["detail"]["field"] == "client_approval"
        assert stored(seeded)[0][4] == "someone-before"

    def test_edits_merge_and_null_clears(self, seeded, client_for):
        body = (
            client_for()
            .put(URL, json={"fields": {"client_approval": None, "target_cost": 300000}})
            .json()
        )

        assert body["fields"]["client_approval"] is None
        assert body["fields"]["target_cost"] == 300000
        assert body["fields"]["alternatives"] == PACKAGE["alternatives"]
        assert body["permissions"] == {"can_edit": True, "can_promote": False}

    def test_the_completing_edit_enables_promotion(self, db, client_for):
        seed(db, package={**PACKAGE, "client_approval": None})
        client = client_for()
        assert client.get(URL).json()["permissions"]["can_promote"] is False

        body = client.put(URL, json={"fields": {"client_approval": {"date": "2026-12-01"}}}).json()

        assert body["permissions"] == {"can_edit": True, "can_promote": True}

    @pytest.mark.parametrize("role", ["partner", "architect", "site_collaborator"])
    def test_any_editor_of_the_project_saves(self, seeded, client_for, role):
        response = client_for(role=role).put(URL, json={"fields": {"target_cost": 1}})

        assert response.status_code == 200
        assert stored(seeded)[0][1] == 1.0

    def test_the_edit_is_audited(self, seeded, client_for):
        client_for().put(URL, json={"fields": {"target_cost": 300000}})

        assert audit_rows(seeded) == [
            (
                "preliminary_package",
                "update",
                "ok",
                {"target_cost": 250000},
                {"target_cost": 300000},
                None,
            )
        ]

    def test_it_never_changes_the_phase(self, seeded, client_for):
        client_for().put(URL, json={"fields": {"target_cost": 1}})

        project = project_of(seeded)
        assert project.current_phase == 3
        assert frozen_of(seeded) == []
        assert seeded.exit_deliverables[(project.id, 3)].content == {}
        assert seeded.exit_deliverables[(project.id, 3)].complete is False
        assert seeded.exit_deliverables[(project.id, 3)].approved is False

    @pytest.mark.parametrize(
        ("role", "qualifications"),
        [("administration", ()), ("administration", ("sponsor",))],
    )
    def test_without_edition_is_403_audited_and_saves_nothing(
        self, seeded, client_for, role, qualifications
    ):
        before = stored(seeded)

        response = client_for(role=role, qualifications=qualifications).put(
            URL, json={"fields": {"target_cost": 1}}
        )

        assert response.status_code == 403
        detail = response.json()["detail"]
        assert detail["code"] == "no_authority"
        assert detail["allowed"] == EDITORS
        assert stored(seeded) == before
        assert [(e[0], e[1], e[2], e[4]) for e in audit_rows(seeded)] == [
            ("preliminary_package", "update", "rejected", {"error": "no_authority"})
        ]

    @pytest.mark.parametrize("phase", [2, 4, 7])
    def test_outside_phase_3_is_409_audited(self, db, client_for, phase):
        seed(db, phase=phase)

        response = client_for().put(URL, json={"fields": {"target_cost": 1}})

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "package_not_editable"
        assert [(e[1], e[2], e[3], e[4]) for e in audit_rows(db)] == [
            ("update", "rejected", {"phase": phase}, {"error": "package_not_editable"})
        ]
        assert db.preliminary_packages == {}

    @pytest.mark.parametrize(
        ("fields", "code", "field"),
        [
            ({"bogus": "x"}, "unknown_field", "bogus"),
            ({"target_cost": "100"}, "invalid_field", "target_cost"),
            ({"target_cost": 0}, "invalid_field", "target_cost"),
            ({"target_cost": 1e12}, "invalid_field", "target_cost"),
            ({"target_cost": 10.123}, "invalid_field", "target_cost"),
            ({"alternatives": "One"}, "invalid_field", "alternatives"),
            ({"alternatives": ["x" * 501]}, "invalid_field", "alternatives"),
            ({"alternatives": ["a\u0000b"]}, "invalid_field", "alternatives"),
            ({"materiality_links": ["ftp://example.test/a"]}, "invalid_field", "materiality_links"),
            ({"materiality_links": ["javascript:alert(1)"]}, "invalid_field", "materiality_links"),
            ({"client_approval": "2026-12-01"}, "invalid_field", "client_approval"),
            ({"client_approval": {"date": "2026-02-30"}}, "invalid_field", "client_approval"),
        ],
    )
    def test_invalid_input_is_422_audited_and_saves_nothing(
        self, seeded, client_for, fields, code, field
    ):
        before = stored(seeded)

        response = client_for().put(URL, json={"fields": fields})

        assert response.status_code == 422
        detail = response.json()["detail"]
        assert (detail["code"], detail["field"]) == (code, field)
        assert stored(seeded) == before
        assert [(e[2], e[4]) for e in audit_rows(seeded)] == [("rejected", {"error": code})]

    @pytest.mark.parametrize("body", [{}, {"fields": {}}, {"fields": []}, {"fields": "x"}])
    def test_an_empty_or_malformed_change_is_422_invalid_request(self, seeded, client_for, body):
        response = client_for().put(URL, json=body)

        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "invalid_request"

    def test_the_stored_text_survives_non_ascii_characters(self, seeded, client_for):
        client = client_for()

        client.put(URL, json={"fields": {"alternatives": ["Ñandú — ü 家"]}})

        assert client.get(URL).json()["fields"]["alternatives"] == ["Ñandú — ü 家"]

    def test_unknown_project_is_404(self, seeded, client_for):
        response = client_for().put(
            "/api/projects/PRY-2026-999/preliminary-package", json={"fields": {"target_cost": 1}}
        )

        assert response.status_code == 404


class TestPromote:
    def test_200_with_the_contract(self, seeded, client_for):
        response = client_for().post(PROMOTE)

        assert response.status_code == 200
        body = response.json()
        assert (body["code"], body["action"]) == (CODE, "promote")
        assert (body["previous_phase"], body["current_phase"], body["frozen_version"]) == (3, 4, 1)
        package = body["package"]
        assert (package["phase"], package["frozen_version"]) == (4, 1)
        assert package["fields"] == PACKAGE
        assert package["completeness"]["complete"] is True
        assert package["permissions"] == {"can_edit": False, "can_promote": False}

    def test_the_project_moves_to_phase_4_and_its_deliverable_opens(self, seeded, client_for):
        client_for().post(PROMOTE)

        project = project_of(seeded)
        assert project.current_phase == 4
        deliveries = [
            (phase, row.complete, row.approved)
            for (pid, phase), row in seeded.exit_deliverables.items()
            if pid == project.id
        ]
        assert sorted(deliveries) == [(3, True, True), (4, False, False)]

    def test_one_frozen_version_1_of_phase_3_holds_the_package(self, seeded, client_for):
        client_for().post(PROMOTE)

        ((frozen,),) = [frozen_of(seeded)]
        assert (frozen.phase, frozen.version) == (3, 1)
        assert frozen.frozen_by == USER
        assert frozen.content == {"preliminary_package": PACKAGE}

    @pytest.mark.parametrize("role", ["project_director", "partner", "architect"])
    def test_the_frozen_package_is_read_only_for_everyone(self, seeded, client_for, role):
        client_for().post(PROMOTE)

        body = client_for(role=role).get(URL).json()

        assert body["permissions"] == {"can_edit": False, "can_promote": False}

    def test_put_after_promoting_is_409(self, seeded, client_for):
        client = client_for()
        client.post(PROMOTE)

        response = client.put(URL, json={"fields": {"target_cost": 1}})

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "package_not_editable"

    def test_promoting_twice_is_409(self, seeded, client_for):
        client = client_for()
        client.post(PROMOTE)

        response = client.post(PROMOTE)

        assert response.status_code == 409
        assert len(frozen_of(seeded)) == 1

    def test_audit_has_the_promotion_and_the_freeze(self, seeded, client_for):
        client_for().post(PROMOTE)

        events = audit_rows(seeded)
        assert ("project", "promote", "ok", {"phase": 3}, {"phase": 4}, 1) in events
        assert (
            "preliminary_package",
            "freeze",
            "ok",
            {"phase": 3},
            {"frozen_version": 1},
            1,
        ) in events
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
        ] == [("promote", 3, 4, "ok")]


class TestRejections:
    def test_incomplete_is_422_with_every_point_and_nothing_changes(self, base_db, client_for):
        response = client_for().post(PROMOTE)

        assert response.status_code == 422
        detail = response.json()["detail"]
        assert detail["code"] == "incomplete_deliverable"
        assert detail["missing"] == [
            "Alternativas estudiadas",
            "Coste objetivo",
            "Materialidad e imágenes",
            "Aprobación del cliente",
        ]
        project = project_of(base_db)
        assert project.current_phase == 3
        assert frozen_of(base_db) == []
        assert base_db.promotions == []
        assert audit_rows(base_db) == [
            (
                "preliminary_package",
                "promote",
                "rejected",
                {"phase": 3},
                {"error": "incomplete_deliverable"},
                None,
            )
        ]

    @pytest.mark.parametrize(
        ("missing_field", "label"),
        [
            ("alternatives", "Alternativas estudiadas"),
            ("target_cost", "Coste objetivo"),
            ("materiality_links", "Materialidad e imágenes"),
            ("client_approval", "Aprobación del cliente"),
        ],
    )
    def test_each_point_blocks_on_its_own(self, db, client_for, missing_field, label):
        seed(db, package={**PACKAGE, missing_field: EMPTY[missing_field]})

        response = client_for().post(PROMOTE)

        assert response.status_code == 422
        assert response.json()["detail"]["missing"] == [label]

    @pytest.mark.parametrize(
        ("role", "qualifications"),
        [
            ("partner", ()),
            ("director", ()),
            ("architect", ()),
            ("technical_lead", ()),
            ("site_collaborator", ()),
            ("administration", ("licensed_signatory",)),
        ],
    )
    def test_only_the_project_director_promotes_403_audited(
        self, seeded, client_for, role, qualifications
    ):
        response = client_for(role=role, qualifications=qualifications).post(PROMOTE)

        assert response.status_code == 403
        assert response.json()["detail"]["code"] == "no_authority"
        assert response.json()["detail"]["allowed"] == ["Director de proyecto"]
        assert project_of(seeded).current_phase == 3
        assert frozen_of(seeded) == []
        assert [(e[0], e[1], e[2], e[4]) for e in audit_rows(seeded)] == [
            ("preliminary_package", "promote", "rejected", {"error": "no_authority"})
        ]

    def test_unknown_project_is_404(self, seeded, client_for):
        response = client_for().post("/api/projects/PRY-2026-999/preliminary-package/promote")

        assert response.status_code == 404

    @pytest.mark.parametrize("phase", [0, 1, 2, 4])
    def test_outside_phase_3_is_409(self, db, client_for, phase):
        seed(db, phase=phase)

        response = client_for().post(PROMOTE)

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "package_not_editable"

    def test_the_generic_promotion_route_cannot_skip_the_package(self, base_db, client_for):
        project = project_of(base_db)
        for row in base_db.exit_deliverables.values():
            row.complete = True
            row.approved = True
        response = client_for().post(f"/api/projects/{CODE}/promote")

        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "incomplete_deliverable"
        assert project.current_phase == 3

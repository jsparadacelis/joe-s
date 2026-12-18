"""RGB-35 against real Postgres: GET/PUT/POST of the preliminary package, permissions by role
(AUTH_MODE=dev: the functions in the project come from the studio role), the single frozen
version 1 of phase 3, RLS, audit and the race of promotions over HTTP."""

import threading

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb

from backend.app.api.dependencies import get_settings
from backend.app.api.main import create_app
from backend.app.shared.config import Settings
from backend.app.shared.db import study_transaction
from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations
from backend.app.study.domain.context import RequestContext, Role

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
CODE = "PRY-2026-001"
URL = f"/api/projects/{CODE}/preliminary-package"
PROMOTE = f"{URL}/promote"
USER = "demo-user"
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


def seed(url, phase=3, package=None):
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO studies (id, name) VALUES (%s, 'A (sample)'), (%s, 'B (sample)')",
            (STUDY_A, STUDY_B),
        )
        admin.execute(
            "INSERT INTO projects (study_id, code, name, current_phase) VALUES "
            "(%s, %s, 'House (sample)', %s)",
            (STUDY_A, CODE, phase),
        )
        if phase == 3:
            admin.execute(
                "INSERT INTO exit_deliverables (study_id, project_id, phase, content) "
                "SELECT study_id, id, 3, '{}'::jsonb FROM projects"
            )
        if package is not None:
            approval = package["client_approval"] or {}
            admin.execute(
                "INSERT INTO preliminary_packages (study_id, project_id, alternatives, "
                "target_cost, materiality_links, client_approval_date, "
                "client_approval_registered_by) SELECT study_id, id, %s, %s, %s, %s, %s "
                "FROM projects",
                (
                    Jsonb(package["alternatives"]),
                    package["target_cost"],
                    Jsonb(package["materiality_links"]),
                    approval.get("date"),
                    approval.get("registered_by"),
                ),
            )


@pytest.fixture
def base_url(schema_url):
    url, _ = schema_url
    apply_migrations(url, MIGRATIONS_DIR)
    return url


@pytest.fixture
def url(base_url):
    seed(base_url, package=PACKAGE)
    return base_url


@pytest.fixture
def empty_url(base_url):
    seed(base_url)
    return base_url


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


def audit_rows(url):
    return rows(
        url,
        "SELECT entity, action, outcome, old_value, new_value, version FROM audit_events "
        "ORDER BY created_at, id",
    )


def stored(url):
    return rows(
        url,
        "SELECT alternatives, target_cost::float8, materiality_links, "
        "client_approval_date::text, client_approval_registered_by FROM preliminary_packages",
    )


class TestGet:
    def test_the_live_package(self, url, client_for):
        response = client_for(url).get(URL)

        assert response.status_code == 200
        body = response.json()
        assert (body["code"], body["phase"], body["frozen_version"]) == (CODE, 3, None)
        assert body["fields"] == PACKAGE
        assert body["completeness"]["complete"] is True
        assert body["permissions"] == {"can_edit": True, "can_promote": True}

    def test_without_a_row_the_package_is_empty_and_lists_every_point(self, empty_url, client_for):
        body = client_for(empty_url).get(URL).json()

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
        self, url, client_for, role
    ):
        body = client_for(url, role=role).get(URL).json()

        assert body["permissions"] == {"can_edit": True, "can_promote": False}

    @pytest.mark.parametrize(
        ("role", "qualifications"),
        [("administration", ()), ("administration", ("licensed_signatory",))],
    )
    def test_the_rest_only_read(self, url, client_for, role, qualifications):
        response = client_for(url, role=role, qualifications=qualifications).get(URL)

        assert response.status_code == 200
        assert response.json()["fields"] == PACKAGE
        assert response.json()["permissions"] == {"can_edit": False, "can_promote": False}

    @pytest.mark.parametrize("phase", [0, 1, 2])
    def test_before_phase_3_there_is_no_package(self, base_url, client_for, phase):
        seed(base_url, phase=phase)

        response = client_for(base_url).get(URL)

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "package_not_found"

    def test_unknown_project(self, url, client_for):
        response = client_for(url).get("/api/projects/PRY-2026-999/preliminary-package")

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "project_not_found"

    def test_another_study_gets_404(self, url, client_for):
        response = client_for(url, study_id=STUDY_B).get(URL)

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "project_not_found"

    def test_reading_writes_nothing(self, url, client_for):
        before = stored(url)

        client_for(url).get(URL)

        assert audit_rows(url) == []
        assert stored(url) == before


class TestPut:
    def test_saves_and_returns_the_package(self, empty_url, client_for):
        client = client_for(empty_url)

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

    def test_the_approval_is_registered_by_the_caller(self, url, client_for):
        body = (
            client_for(url)
            .put(URL, json={"fields": {"client_approval": {"date": "2026-12-05"}}})
            .json()
        )

        assert body["fields"]["client_approval"] == {"date": "2026-12-05", "registered_by": USER}
        assert stored(url)[0][3:] == ("2026-12-05", USER)

    def test_the_client_cannot_say_who_registered_the_approval(self, url, client_for):
        response = client_for(url).put(
            URL,
            json={"fields": {"client_approval": {"date": "2026-12-05", "registered_by": "x"}}},
        )

        assert response.status_code == 422
        assert response.json()["detail"]["field"] == "client_approval"
        assert stored(url)[0][4] == "someone-before"

    def test_edits_merge_and_null_clears(self, url, client_for):
        body = (
            client_for(url)
            .put(URL, json={"fields": {"client_approval": None, "target_cost": 300000}})
            .json()
        )

        assert body["fields"]["client_approval"] is None
        assert body["fields"]["target_cost"] == 300000
        assert body["fields"]["alternatives"] == PACKAGE["alternatives"]
        assert body["permissions"] == {"can_edit": True, "can_promote": False}

    def test_the_completing_edit_enables_promotion(self, base_url, client_for):
        seed(base_url, package={**PACKAGE, "client_approval": None})
        client = client_for(base_url)
        assert client.get(URL).json()["permissions"]["can_promote"] is False

        body = client.put(URL, json={"fields": {"client_approval": {"date": "2026-12-01"}}}).json()

        assert body["permissions"] == {"can_edit": True, "can_promote": True}

    @pytest.mark.parametrize("role", ["partner", "architect", "site_collaborator"])
    def test_any_editor_of_the_project_saves(self, url, client_for, role):
        response = client_for(url, role=role).put(URL, json={"fields": {"target_cost": 1}})

        assert response.status_code == 200
        assert stored(url)[0][1] == 1.0

    def test_the_edit_is_audited(self, url, client_for):
        client_for(url).put(URL, json={"fields": {"target_cost": 300000}})

        assert audit_rows(url) == [
            (
                "preliminary_package",
                "update",
                "ok",
                {"target_cost": 250000},
                {"target_cost": 300000},
                None,
            )
        ]

    def test_it_never_changes_the_phase(self, url, client_for):
        client_for(url).put(URL, json={"fields": {"target_cost": 1}})

        assert rows(url, "SELECT current_phase FROM projects") == [(3,)]
        assert rows(url, "SELECT count(*) FROM frozen_versions") == [(0,)]
        assert rows(url, "SELECT content, complete, approved FROM exit_deliverables") == [
            ({}, False, False)
        ]

    @pytest.mark.parametrize(
        ("role", "qualifications"),
        [("administration", ()), ("administration", ("sponsor",))],
    )
    def test_without_edition_is_403_audited_and_saves_nothing(
        self, url, client_for, role, qualifications
    ):
        before = stored(url)

        response = client_for(url, role=role, qualifications=qualifications).put(
            URL, json={"fields": {"target_cost": 1}}
        )

        assert response.status_code == 403
        detail = response.json()["detail"]
        assert detail["code"] == "no_authority"
        assert detail["allowed"] == EDITORS
        assert stored(url) == before
        assert [(e[0], e[1], e[2], e[4]) for e in audit_rows(url)] == [
            ("preliminary_package", "update", "rejected", {"error": "no_authority"})
        ]

    @pytest.mark.parametrize("phase", [2, 4, 7])
    def test_outside_phase_3_is_409_audited(self, base_url, client_for, phase):
        seed(base_url, phase=phase)

        response = client_for(base_url).put(URL, json={"fields": {"target_cost": 1}})

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "package_not_editable"
        assert [(e[1], e[2], e[3], e[4]) for e in audit_rows(base_url)] == [
            ("update", "rejected", {"phase": phase}, {"error": "package_not_editable"})
        ]
        assert rows(base_url, "SELECT count(*) FROM preliminary_packages") == [(0,)]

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
        self, url, client_for, fields, code, field
    ):
        before = stored(url)

        response = client_for(url).put(URL, json={"fields": fields})

        assert response.status_code == 422
        detail = response.json()["detail"]
        assert (detail["code"], detail["field"]) == (code, field)
        assert stored(url) == before
        assert [(e[2], e[4]) for e in audit_rows(url)] == [("rejected", {"error": code})]

    @pytest.mark.parametrize("body", [{}, {"fields": {}}, {"fields": []}, {"fields": "x"}])
    def test_an_empty_or_malformed_change_is_422_invalid_request(self, url, client_for, body):
        response = client_for(url).put(URL, json=body)

        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "invalid_request"

    def test_the_stored_text_survives_non_ascii_characters(self, url, client_for):
        client = client_for(url)

        client.put(URL, json={"fields": {"alternatives": ["Ñandú — ü 家"]}})

        assert client.get(URL).json()["fields"]["alternatives"] == ["Ñandú — ü 家"]

    def test_unknown_project_is_404(self, url, client_for):
        response = client_for(url).put(
            "/api/projects/PRY-2026-999/preliminary-package", json={"fields": {"target_cost": 1}}
        )

        assert response.status_code == 404

    def test_another_study_gets_404_and_changes_nothing(self, url, client_for):
        before = stored(url)

        response = client_for(url, study_id=STUDY_B).put(URL, json={"fields": {"target_cost": 1}})

        assert response.status_code == 404
        assert stored(url) == before


class TestPromote:
    def test_200_with_the_contract(self, url, client_for):
        response = client_for(url).post(PROMOTE)

        assert response.status_code == 200
        body = response.json()
        assert (body["code"], body["action"]) == (CODE, "promote")
        assert (body["previous_phase"], body["current_phase"], body["frozen_version"]) == (3, 4, 1)
        package = body["package"]
        assert (package["phase"], package["frozen_version"]) == (4, 1)
        assert package["fields"] == PACKAGE
        assert package["completeness"]["complete"] is True
        assert package["permissions"] == {"can_edit": False, "can_promote": False}

    def test_the_project_moves_to_phase_4_and_its_deliverable_opens(self, url, client_for):
        client_for(url).post(PROMOTE)

        assert rows(url, "SELECT current_phase FROM projects") == [(4,)]
        assert rows(
            url, "SELECT phase, complete, approved FROM exit_deliverables ORDER BY phase"
        ) == [(3, True, True), (4, False, False)]

    def test_one_frozen_version_1_of_phase_3_holds_the_package(self, url, client_for):
        client_for(url).post(PROMOTE)

        ((phase, version, content, frozen_by),) = rows(
            url, "SELECT phase, version, content, frozen_by FROM frozen_versions"
        )
        assert (phase, version) == (3, 1)
        assert frozen_by == USER
        assert content == {"preliminary_package": PACKAGE}

    def test_the_frozen_version_is_immutable(self, url, client_for):
        client_for(url).post(PROMOTE)

        for sql in ("UPDATE frozen_versions SET content = '{}'", "DELETE FROM frozen_versions"):
            with pytest.raises(psycopg.Error):
                with study_transaction(url, RequestContext(STUDY_A, USER, Role.PARTNER)) as conn:
                    conn.execute(sql)
        assert rows(url, "SELECT count(*) FROM frozen_versions") == [(1,)]

    def test_get_afterwards_returns_the_frozen_version_not_the_draft(self, url, client_for):
        client = client_for(url)
        promoted = client.post(PROMOTE).json()["package"]
        with psycopg.connect(url, autocommit=True) as admin:
            admin.execute("UPDATE preliminary_packages SET target_cost = 1")

        body = client.get(URL).json()

        assert body == promoted
        assert body["fields"]["target_cost"] == 250000

    @pytest.mark.parametrize("role", ["project_director", "partner", "architect"])
    def test_the_frozen_package_is_read_only_for_everyone(self, url, client_for, role):
        client_for(url).post(PROMOTE)

        body = client_for(url, role=role).get(URL).json()

        assert body["permissions"] == {"can_edit": False, "can_promote": False}

    def test_put_after_promoting_is_409(self, url, client_for):
        client = client_for(url)
        client.post(PROMOTE)

        response = client.put(URL, json={"fields": {"target_cost": 1}})

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "package_not_editable"

    def test_promoting_twice_is_409(self, url, client_for):
        client = client_for(url)
        client.post(PROMOTE)

        response = client.post(PROMOTE)

        assert response.status_code == 409
        assert rows(url, "SELECT count(*) FROM frozen_versions") == [(1,)]

    def test_audit_has_the_promotion_and_the_freeze(self, url, client_for):
        client_for(url).post(PROMOTE)

        events = audit_rows(url)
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

    def test_the_promotion_is_recorded(self, url, client_for):
        client_for(url).post(PROMOTE)

        assert rows(url, "SELECT action, from_phase, to_phase, outcome FROM promotions") == [
            ("promote", 3, 4, "ok")
        ]


class TestRejections:
    def test_incomplete_is_422_with_every_point_and_nothing_changes(self, empty_url, client_for):
        response = client_for(empty_url).post(PROMOTE)

        assert response.status_code == 422
        detail = response.json()["detail"]
        assert detail["code"] == "incomplete_deliverable"
        assert detail["missing"] == [
            "Alternativas estudiadas",
            "Coste objetivo",
            "Materialidad e imágenes",
            "Aprobación del cliente",
        ]
        assert rows(empty_url, "SELECT current_phase FROM projects") == [(3,)]
        assert rows(empty_url, "SELECT count(*) FROM frozen_versions") == [(0,)]
        assert rows(empty_url, "SELECT count(*) FROM promotions") == [(0,)]
        assert audit_rows(empty_url) == [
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
    def test_each_point_blocks_on_its_own(self, base_url, client_for, missing_field, label):
        seed(base_url, package={**PACKAGE, missing_field: EMPTY[missing_field]})

        response = client_for(base_url).post(PROMOTE)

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
        self, url, client_for, role, qualifications
    ):
        response = client_for(url, role=role, qualifications=qualifications).post(PROMOTE)

        assert response.status_code == 403
        assert response.json()["detail"]["code"] == "no_authority"
        assert response.json()["detail"]["allowed"] == ["Director de proyecto"]
        assert rows(url, "SELECT current_phase FROM projects") == [(3,)]
        assert rows(url, "SELECT count(*) FROM frozen_versions") == [(0,)]
        assert [(e[0], e[1], e[2], e[4]) for e in audit_rows(url)] == [
            ("preliminary_package", "promote", "rejected", {"error": "no_authority"})
        ]

    def test_unknown_project_is_404(self, url, client_for):
        response = client_for(url).post("/api/projects/PRY-2026-999/preliminary-package/promote")

        assert response.status_code == 404

    def test_another_study_gets_404_and_changes_nothing(self, url, client_for):
        response = client_for(url, study_id=STUDY_B).post(PROMOTE)

        assert response.status_code == 404
        assert rows(url, "SELECT current_phase FROM projects") == [(3,)]
        assert rows(url, "SELECT count(*) FROM frozen_versions") == [(0,)]

    def test_another_study_cannot_read_the_frozen_package(self, url, client_for):
        client_for(url).post(PROMOTE)

        assert client_for(url, study_id=STUDY_B).get(URL).status_code == 404

    @pytest.mark.parametrize("phase", [0, 1, 2, 4])
    def test_outside_phase_3_is_409(self, base_url, client_for, phase):
        seed(base_url, phase=phase)

        response = client_for(base_url).post(PROMOTE)

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "package_not_editable"

    def test_the_generic_promotion_route_cannot_skip_the_package(self, empty_url, client_for):
        with psycopg.connect(empty_url, autocommit=True) as admin:
            admin.execute("UPDATE exit_deliverables SET complete = true, approved = true")

        response = client_for(empty_url).post(f"/api/projects/{CODE}/promote")

        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "incomplete_deliverable"
        assert rows(empty_url, "SELECT current_phase FROM projects") == [(3,)]


class TestConcurrency:
    def test_parallel_promotions_one_wins_and_the_rest_are_audited_409(self, url, client_for):
        attempts = 6
        barrier = threading.Barrier(attempts)
        statuses: list[int] = []

        def attempt():
            client = client_for(url)
            barrier.wait()
            statuses.append(client.post(PROMOTE).status_code)

        threads = [threading.Thread(target=attempt) for _ in range(attempts)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert sorted(statuses) == [200] + [409] * (attempts - 1)
        assert rows(url, "SELECT current_phase FROM projects") == [(4,)]
        assert rows(url, "SELECT phase, version FROM frozen_versions") == [(3, 1)]
        assert rows(url, "SELECT count(*) FROM promotions") == [(1,)]
        rejected = [e for e in audit_rows(url) if e[2] == "rejected"]
        assert [(e[0], e[1], e[3], e[4]) for e in rejected] == [
            ("preliminary_package", "promote", {"phase": 4}, {"error": "package_not_editable"})
        ] * (attempts - 1)

    def test_an_edit_racing_a_promotion_is_either_frozen_or_refused(self, url, client_for):
        barrier = threading.Barrier(2)
        results = {}

        def promote():
            barrier.wait()
            results["promote"] = client_for(url).post(PROMOTE).status_code

        def edit():
            barrier.wait()
            results["edit"] = (
                client_for(url)
                .put(URL, json={"fields": {"alternatives": ["Racing (sample)"]}})
                .status_code
            )

        threads = [threading.Thread(target=promote), threading.Thread(target=edit)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert results["promote"] == 200
        assert results["edit"] in (200, 409)
        ((content,),) = rows(url, "SELECT content FROM frozen_versions")
        assert content["preliminary_package"]["alternatives"] == (
            ["Racing (sample)"] if results["edit"] == 200 else PACKAGE["alternatives"]
        )

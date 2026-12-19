"""RGB-35 against real Postgres: end-to-end GET/PUT/POST of the preliminary package, RLS
between studies, the single immutable frozen version 1 of phase 3 and the races of promotions.

The HTTP contract, validations, permissions and rejection details over the in-memory
repositories live in `test_preliminary_routes_fakes.py`; what depends on Postgres (RLS, frozen
versions, transaction rollback, row locks) stays here.
"""

import threading

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb

from backend.app.api.dependencies import get_settings
from backend.app.api.main import create_app
from backend.app.shared.config import Settings
from backend.app.shared.db import study_transaction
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


class TestGet:
    def test_the_live_package(self, url, client_for):
        response = client_for(url).get(URL)

        assert response.status_code == 200
        body = response.json()
        assert (body["code"], body["phase"], body["frozen_version"]) == (CODE, 3, None)
        assert body["fields"] == PACKAGE
        assert body["completeness"]["complete"] is True
        assert body["permissions"] == {"can_edit": True, "can_promote": True}

    def test_another_study_gets_404(self, url, client_for):
        response = client_for(url, study_id=STUDY_B).get(URL)

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "project_not_found"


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
        assert client.get(URL).json() == body
        assert rows(
            empty_url,
            "SELECT alternatives, target_cost::float8, materiality_links, "
            "client_approval_date::text FROM preliminary_packages",
        ) == [(["Rehabilitation (sample)"], 1200.5, ["https://example.test/a"], None)]

    def test_another_study_gets_404_and_changes_nothing(self, url, client_for):
        before = rows(url, "SELECT alternatives, target_cost FROM preliminary_packages")

        response = client_for(url, study_id=STUDY_B).put(URL, json={"fields": {"target_cost": 1}})

        assert response.status_code == 404
        assert rows(url, "SELECT alternatives, target_cost FROM preliminary_packages") == before


class TestPromote:
    def test_200_and_one_frozen_version_holds_the_package(self, url, client_for):
        response = client_for(url).post(PROMOTE)

        assert response.status_code == 200
        ((phase, version, content, frozen_by),) = rows(
            url, "SELECT phase, version, content, frozen_by FROM frozen_versions"
        )
        assert (phase, version) == (3, 1)
        assert frozen_by == USER
        assert content == {"preliminary_package": PACKAGE}
        assert rows(
            url, "SELECT phase, complete, approved FROM exit_deliverables ORDER BY phase"
        ) == [(3, True, True), (4, False, False)]
        assert rows(url, "SELECT action, from_phase, to_phase, outcome FROM promotions") == [
            ("promote", 3, 4, "ok")
        ]

    def test_get_afterwards_returns_the_frozen_version_not_the_draft(self, url, client_for):
        client = client_for(url)
        promoted = client.post(PROMOTE).json()["package"]
        with psycopg.connect(url, autocommit=True) as admin:
            admin.execute("UPDATE preliminary_packages SET target_cost = 1")

        body = client.get(URL).json()

        assert body == promoted
        assert body["fields"]["target_cost"] == 250000

    def test_the_frozen_version_is_immutable(self, url, client_for):
        client_for(url).post(PROMOTE)

        for sql in ("UPDATE frozen_versions SET content = '{}'", "DELETE FROM frozen_versions"):
            with pytest.raises(psycopg.Error):
                with study_transaction(url, RequestContext(STUDY_A, USER, Role.PARTNER)) as conn:
                    conn.execute(sql)
        assert rows(url, "SELECT count(*) FROM frozen_versions") == [(1,)]

    def test_another_study_gets_404_and_changes_nothing(self, url, client_for):
        response = client_for(url, study_id=STUDY_B).post(PROMOTE)

        assert response.status_code == 404
        assert rows(url, "SELECT current_phase FROM projects") == [(3,)]
        assert rows(url, "SELECT count(*) FROM frozen_versions") == [(0,)]

    def test_another_study_cannot_read_the_frozen_package(self, url, client_for):
        client_for(url).post(PROMOTE)

        assert client_for(url, study_id=STUDY_B).get(URL).status_code == 404


class TestRejections:
    def test_the_generic_promotion_route_cannot_skip_the_package(self, empty_url, client_for):
        with psycopg.connect(empty_url, autocommit=True) as admin:
            admin.execute("UPDATE exit_deliverables SET complete = true, approved = true")

        response = client_for(empty_url).post(f"/api/projects/{CODE}/promote")

        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "incomplete_deliverable"
        assert rows(empty_url, "SELECT current_phase FROM projects") == [(3,)]
        assert audit_rows(empty_url) == [
            (
                "project",
                "promote",
                "rejected",
                {"phase": 3},
                {"error": "incomplete_deliverable"},
                None,
            )
        ]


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

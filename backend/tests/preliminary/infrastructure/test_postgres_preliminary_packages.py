"""PostgresPreliminaryPackages (RGB-35) on real Postgres: migration 022, RLS and the adapter.

Names fixed here: backend.app.preliminary.infrastructure.postgres_preliminary_packages with
PostgresPreliminaryPackages(conn):
- get_project(code, lock=False) -> PackageProject | None (`lock` takes the row FOR UPDATE);
- get_package(project_id) -> dict: {} without a row; otherwise the four fields, `target_cost` as
  an int when whole and a float otherwise (never Decimal), `client_approval` as
  {"date": "YYYY-MM-DD", "registered_by": ...} or None;
- save_package(project_id, package) upserts the row of `preliminary_packages` (the four fields;
  never touches exit_deliverables nor frozen_versions);
- finalize(project_id, content) replaces the phase 3 exit deliverable content, complete and
  approved (creating it if missing), and keeps the draft row as history;
- get_frozen(project_id, phase) -> latest frozen content or None.
"""

import threading
import time

import psycopg
import pytest
from psycopg.types.json import Jsonb

from backend.app.preliminary.domain.ports import PackageProject
from backend.app.preliminary.infrastructure.postgres_preliminary_packages import (
    PostgresPreliminaryPackages,
)
from backend.app.shared.db import study_transaction
from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations
from backend.app.study.domain.context import RequestContext, Role

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
CODE = "PRY-2026-001"
OTHER_CODE = "PRY-2026-002"
PACKAGE = {
    "alternatives": ["Rehabilitation (sample)", "Two-storey extension (sample)"],
    "target_cost": 250000,
    "materiality_links": ["https://example.test/anteproyecto"],
    "client_approval": {"date": "2026-12-01", "registered_by": "demo-user"},
}


def a_context(study_id=STUDY_A):
    return RequestContext(study_id=study_id, user_id="demo-user", role=Role.PROJECT_DIRECTOR)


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
            "(%s, %s, 'House (sample)', 3), (%s, %s, 'Other house (sample)', 3)",
            (STUDY_A, CODE, STUDY_B, OTHER_CODE),
        )
    return url


def project_id(url, code=CODE):
    with psycopg.connect(url, autocommit=True) as admin:
        return admin.execute("SELECT id::text FROM projects WHERE code = %s", (code,)).fetchone()[0]


def rows(url, sql, params=()):
    with psycopg.connect(url, autocommit=True) as admin:
        return admin.execute(sql, params).fetchall()


def package_rows(url):
    return rows(
        url,
        "SELECT p.code, k.alternatives, k.target_cost::float8, k.materiality_links, "
        "k.client_approval_date::text, k.client_approval_registered_by "
        "FROM preliminary_packages k JOIN projects p ON p.id = k.project_id ORDER BY p.code",
    )


def insert_package(url, code=CODE, **columns):
    values = {
        "alternatives": Jsonb(["Stored (sample)"]),
        "target_cost": 1000,
        "materiality_links": Jsonb(["https://example.test/stored"]),
        "client_approval_date": None,
        "client_approval_registered_by": None,
        **columns,
    }
    names = ", ".join(values)
    placeholders = ", ".join(["%s"] * len(values))
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            f"INSERT INTO preliminary_packages (study_id, project_id, {names}) "
            f"SELECT study_id, id, {placeholders} FROM projects WHERE code = %s",
            (*values.values(), code),
        )


def seed_deliverable(url, phase, content, complete=False, approved=False):
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO exit_deliverables (study_id, project_id, phase, content, complete, "
            "approved) SELECT study_id, id, %s, %s, %s, %s FROM projects WHERE code = %s",
            (phase, Jsonb(content), complete, approved, CODE),
        )


def freeze(url, phase, version, content):
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO frozen_versions (study_id, project_id, phase, version, content, "
            "frozen_by) SELECT study_id, id, %s, %s, %s, 'demo-user' FROM projects "
            "WHERE code = %s",
            (phase, version, Jsonb(content), CODE),
        )


def deliverables(url):
    return rows(
        url,
        "SELECT phase, content, complete, approved FROM exit_deliverables ORDER BY phase",
    )


def run(url, action, study_id=STUDY_A):
    with study_transaction(url, a_context(study_id)) as conn:
        return action(PostgresPreliminaryPackages(conn))


class TestMigration:
    def test_the_table_has_forced_rls_with_a_policy(self, url):
        assert rows(url, "SELECT * FROM tables_without_rls()") == []
        ((forced,),) = rows(
            url,
            "SELECT relforcerowsecurity FROM pg_class WHERE relname = 'preliminary_packages' "
            "AND relnamespace = current_schema()::regnamespace",
        )
        assert forced is True

    def test_one_row_per_project(self, url):
        insert_package(url)

        with pytest.raises(psycopg.errors.UniqueViolation):
            insert_package(url)

    def test_empty_lists_and_no_cost_or_approval_by_default(self, url):
        with psycopg.connect(url, autocommit=True) as admin:
            admin.execute(
                "INSERT INTO preliminary_packages (study_id, project_id) "
                "SELECT study_id, id FROM projects WHERE code = %s",
                (CODE,),
            )

        assert package_rows(url) == [(CODE, [], None, [], None, None)]

    @pytest.mark.parametrize("cost", [0, -1])
    def test_the_cost_must_be_positive(self, url, cost):
        with pytest.raises(psycopg.errors.CheckViolation):
            insert_package(url, target_cost=cost)

    @pytest.mark.parametrize("column", ["alternatives", "materiality_links"])
    @pytest.mark.parametrize("value", [{"a": 1}, "text", 3])
    def test_the_lists_must_be_json_arrays(self, url, column, value):
        with pytest.raises(psycopg.errors.CheckViolation):
            insert_package(url, **{column: Jsonb(value)})

    @pytest.mark.parametrize(
        ("date", "registered_by"),
        [("2026-12-01", None), (None, "demo-user"), ("2026-12-01", ""), ("2026-12-01", "  ")],
    )
    def test_the_approval_date_and_who_registered_it_go_together(self, url, date, registered_by):
        with pytest.raises(psycopg.errors.CheckViolation):
            insert_package(
                url, client_approval_date=date, client_approval_registered_by=registered_by
            )

    def test_the_package_belongs_to_a_project_of_the_same_study(self, url):
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            with psycopg.connect(url, autocommit=True) as admin:
                admin.execute(
                    "INSERT INTO preliminary_packages (study_id, project_id) "
                    "SELECT %s, id FROM projects WHERE code = %s",
                    (STUDY_B, CODE),
                )


class TestGetProject:
    def test_returns_id_code_and_phase(self, url):
        assert run(url, lambda p: p.get_project(CODE)) == PackageProject(project_id(url), CODE, 3)

    def test_unknown_code(self, url):
        assert run(url, lambda p: p.get_project("PRY-2026-999")) is None

    def test_another_study_does_not_see_it(self, url):
        assert run(url, lambda p: p.get_project(CODE), study_id=STUDY_B) is None

    def test_lock_serializes_concurrent_writers(self, url):
        order = []
        holding = threading.Event()

        def first():
            with study_transaction(url, a_context()) as conn:
                PostgresPreliminaryPackages(conn).get_project(CODE, lock=True)
                holding.set()
                time.sleep(0.5)
                order.append("first commits")

        def second():
            holding.wait()
            with study_transaction(url, a_context()) as conn:
                PostgresPreliminaryPackages(conn).get_project(CODE, lock=True)
                order.append("second locked")

        threads = [threading.Thread(target=first), threading.Thread(target=second)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert order == ["first commits", "second locked"]


class TestPackage:
    def test_empty_when_there_is_no_row(self, url):
        assert run(url, lambda p: p.get_package(project_id(url))) == {}

    def test_save_creates_the_row_and_reads_it_back(self, url):
        run(url, lambda p: p.save_package(project_id(url), PACKAGE))

        assert run(url, lambda p: p.get_package(project_id(url))) == PACKAGE
        assert package_rows(url) == [
            (
                CODE,
                PACKAGE["alternatives"],
                250000.0,
                PACKAGE["materiality_links"],
                "2026-12-01",
                "demo-user",
            )
        ]

    def test_a_whole_cost_is_read_as_an_int_and_a_fractional_one_as_a_float(self, url):
        run(url, lambda p: p.save_package(project_id(url), PACKAGE))
        whole = run(url, lambda p: p.get_package(project_id(url)))["target_cost"]
        run(url, lambda p: p.save_package(project_id(url), {**PACKAGE, "target_cost": 1200.5}))
        fractional = run(url, lambda p: p.get_package(project_id(url)))["target_cost"]

        assert (whole, type(whole)) == (250000, int)
        assert (fractional, type(fractional)) == (1200.5, float)

    def test_save_replaces_the_whole_package(self, url):
        run(url, lambda p: p.save_package(project_id(url), PACKAGE))
        cleared = {
            "alternatives": ["Only one (sample)"],
            "target_cost": None,
            "materiality_links": [],
            "client_approval": None,
        }

        run(url, lambda p: p.save_package(project_id(url), cleared))

        assert run(url, lambda p: p.get_package(project_id(url))) == cleared
        assert rows(url, "SELECT count(*) FROM preliminary_packages") == [(1,)]

    def test_save_keeps_the_order_of_the_lists_and_non_ascii_text(self, url):
        package = {**PACKAGE, "alternatives": ["Zeta — ñandú", "Alfa 家", "Beta"]}

        run(url, lambda p: p.save_package(project_id(url), package))

        assert run(url, lambda p: p.get_package(project_id(url)))["alternatives"] == [
            "Zeta — ñandú",
            "Alfa 家",
            "Beta",
        ]

    def test_save_updates_the_timestamp(self, url):
        run(url, lambda p: p.save_package(project_id(url), PACKAGE))
        ((first,),) = rows(url, "SELECT updated_at FROM preliminary_packages")
        time.sleep(0.05)

        run(url, lambda p: p.save_package(project_id(url), {**PACKAGE, "target_cost": 1}))

        ((second,),) = rows(url, "SELECT updated_at FROM preliminary_packages")
        assert second > first

    def test_saving_does_not_touch_the_deliverables_nor_the_phase(self, url):
        seed_deliverable(url, 3, {"other": 1})

        run(url, lambda p: p.save_package(project_id(url), PACKAGE))

        assert deliverables(url) == [(3, {"other": 1}, False, False)]
        assert rows(url, "SELECT current_phase FROM projects WHERE code = %s", (CODE,)) == [(3,)]
        assert rows(url, "SELECT count(*) FROM frozen_versions") == [(0,)]


class TestRls:
    def test_another_study_does_not_read_the_package(self, url):
        insert_package(url)

        assert run(url, lambda p: p.get_package(project_id(url)), study_id=STUDY_B) == {}

    def test_another_study_cannot_overwrite_the_package(self, url):
        insert_package(url)
        before = package_rows(url)

        run(url, lambda p: p.save_package(project_id(url), PACKAGE), study_id=STUDY_B)

        assert package_rows(url) == before

    def test_another_study_cannot_create_a_package_for_a_project_it_does_not_see(self, url):
        run(url, lambda p: p.save_package(project_id(url), PACKAGE), study_id=STUDY_B)

        assert package_rows(url) == []

    def test_a_raw_insert_with_another_study_id_is_refused(self, url):
        with pytest.raises(psycopg.Error):
            with study_transaction(url, a_context(STUDY_B)) as conn:
                conn.execute(
                    "INSERT INTO preliminary_packages (study_id, project_id) VALUES (%s, %s)",
                    (STUDY_A, project_id(url)),
                )

        assert package_rows(url) == []

    def test_each_study_sees_only_its_own_rows(self, url):
        insert_package(url)
        insert_package(url, code=OTHER_CODE)

        def visible(study_id):
            with study_transaction(url, a_context(study_id)) as conn:
                return conn.execute(
                    "SELECT p.code FROM preliminary_packages k JOIN projects p "
                    "ON p.id = k.project_id"
                ).fetchall()

        assert visible(STUDY_A) == [(CODE,)]
        assert visible(STUDY_B) == [(OTHER_CODE,)]


class TestFinalize:
    def test_replaces_the_phase_3_content_and_marks_it_complete_and_approved(self, url):
        seed_deliverable(url, 3, {"old": 1})

        run(url, lambda p: p.finalize(project_id(url), {"preliminary_package": PACKAGE}))

        assert deliverables(url) == [(3, {"preliminary_package": PACKAGE}, True, True)]

    def test_creates_the_deliverable_when_missing(self, url):
        run(url, lambda p: p.finalize(project_id(url), {"preliminary_package": PACKAGE}))

        assert deliverables(url) == [(3, {"preliminary_package": PACKAGE}, True, True)]

    def test_other_phases_are_not_touched(self, url):
        seed_deliverable(url, 2, {"brief": {}}, True, True)
        seed_deliverable(url, 4, {"x": 1})

        run(url, lambda p: p.finalize(project_id(url), {"preliminary_package": PACKAGE}))

        assert deliverables(url) == [
            (2, {"brief": {}}, True, True),
            (3, {"preliminary_package": PACKAGE}, True, True),
            (4, {"x": 1}, False, False),
        ]

    def test_the_draft_row_is_kept_as_history(self, url):
        run(url, lambda p: p.save_package(project_id(url), PACKAGE))

        run(url, lambda p: p.finalize(project_id(url), {"preliminary_package": PACKAGE}))

        assert run(url, lambda p: p.get_package(project_id(url))) == PACKAGE

    def test_another_study_cannot_finalize_it(self, url):
        seed_deliverable(url, 3, {"old": 1})

        run(
            url,
            lambda p: p.finalize(project_id(url), {"preliminary_package": PACKAGE}),
            study_id=STUDY_B,
        )

        assert deliverables(url) == [(3, {"old": 1}, False, False)]

    def test_a_rolled_back_transaction_finalizes_nothing(self, url):
        seed_deliverable(url, 3, {"old": 1})

        with pytest.raises(RuntimeError):
            with study_transaction(url, a_context()) as conn:
                PostgresPreliminaryPackages(conn).finalize(
                    project_id(url), {"preliminary_package": PACKAGE}
                )
                raise RuntimeError("boom")

        assert deliverables(url) == [(3, {"old": 1}, False, False)]


class TestGetFrozen:
    def test_returns_the_latest_version_of_the_phase(self, url):
        freeze(url, 3, 1, {"preliminary_package": PACKAGE})
        freeze(url, 2, 1, {"brief": {}})

        assert run(url, lambda p: p.get_frozen(project_id(url), 3)) == {
            "preliminary_package": PACKAGE
        }

    def test_none_when_nothing_is_frozen(self, url):
        assert run(url, lambda p: p.get_frozen(project_id(url), 3)) is None

    def test_another_study_sees_nothing(self, url):
        freeze(url, 3, 1, {"preliminary_package": PACKAGE})

        assert run(url, lambda p: p.get_frozen(project_id(url), 3), study_id=STUDY_B) is None

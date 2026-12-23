"""PostgresStudySnapshot (RGB-44) on real Postgres: one coherent read under RLS, stable order,
isolation between studies and no Supabase Auth identifiers."""

import psycopg
import pytest

from backend.app.export.domain.entities import (
    EXCLUDED_TABLES,
    EXPORTED_ENTITIES,
    exported_names,
    unclassified_tables,
)
from backend.app.export.infrastructure.postgres_study_snapshot import PostgresStudySnapshot
from backend.app.shared.db import study_snapshot_transaction, study_transaction
from backend.app.study.domain.context import RequestContext, Role
from backend.tests.export.infrastructure.conftest import (
    AUTH_SUB,
    B_MARKER,
    NOT_A_MEMBER,
    STUDY_A,
    STUDY_B,
)

pytestmark = pytest.mark.integration


def a_context(study_id=STUDY_A):
    return RequestContext(study_id=study_id, user_id="demo-user", role=Role.PARTNER)


def read(url, study_id=STUDY_A):
    with study_snapshot_transaction(url, a_context(study_id)) as conn:
        return PostgresStudySnapshot(conn, study_id).read()


def entity(snapshot, name):
    return next(e for e in snapshot.entities if e.name == name)


@pytest.fixture
def url(seeded):
    return seeded[0]


class TestWhatIsRead:
    def test_every_catalogued_entity_comes_back_in_catalogue_order(self, url):
        snapshot = read(url)

        assert tuple(e.name for e in snapshot.entities) == exported_names()
        assert snapshot.study_id == STUDY_A

    def test_the_study_itself_is_one_row(self, url):
        studies = entity(read(url), "studies")

        assert len(studies.rows) == 1
        assert STUDY_A in [str(v) for v in studies.rows[0]]

    def test_the_audit_log_is_exported_too(self, url):
        audit = entity(read(url), "audit_events")

        assert len(audit.rows) >= 126
        assert {"user_id", "entity", "action", "outcome", "created_at"} <= set(audit.columns)

    def test_the_rows_the_demo_and_the_extras_created_are_there(self, url):
        snapshot = read(url)
        counts = snapshot.counts()

        assert counts["projects"] == 8
        assert counts["risks"] == 1
        assert counts["decisions"] == 1
        assert counts["deliverables"] == 1
        assert counts["technical_data"] > 100

    def test_columns_are_those_of_the_table_in_table_order_minus_the_omitted_ones(self, url):
        snapshot = read(url)
        with psycopg.connect(url) as conn:
            for exported in EXPORTED_ENTITIES:
                table_columns = [
                    row[0]
                    for row in conn.execute(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_schema = current_schema() AND table_name = %s "
                        "ORDER BY ordinal_position",
                        (exported.name,),
                    )
                ]
                expected = tuple(c for c in table_columns if c not in exported.omitted_columns)
                assert entity(snapshot, exported.name).columns == expected, exported.name

    def test_the_order_columns_of_every_entity_exist_in_its_table(self, url):
        snapshot = read(url)

        for exported in EXPORTED_ENTITIES:
            columns = set(entity(snapshot, exported.name).columns)
            assert set(exported.order_by) <= columns, exported.name

    def test_rows_come_in_the_stable_order_of_the_catalogue(self, url):
        snapshot = read(url)

        codes = [
            row[entity(snapshot, "projects").columns.index("code")]
            for row in entity(snapshot, "projects").rows
        ]
        assert codes == sorted(codes)
        audit_ids = [row[0] for row in entity(snapshot, "audit_events").rows]
        assert audit_ids == sorted(audit_ids)

    def test_two_reads_give_exactly_the_same_snapshot(self, url):
        assert read(url) == read(url)


class TestIsolationBetweenStudies:
    def test_study_a_sees_nothing_of_b(self, url):
        text = repr(read(url))

        assert B_MARKER not in text
        assert "PRY-B-001" not in text
        assert "b.member@example.test" not in text
        assert STUDY_B not in text

    def test_study_b_sees_only_its_own_rows(self, url):
        snapshot = read(url, STUDY_B)

        assert snapshot.counts()["projects"] == 1
        assert snapshot.counts()["risks"] == 1
        assert snapshot.counts()["study_members"] == 1
        assert snapshot.counts()["audit_events"] == 1
        assert STUDY_A not in repr(snapshot)
        assert "ana.export@example.com" not in repr(snapshot)

    def test_an_unknown_study_gets_empty_entities_not_an_error(self, url):
        snapshot = read(url, "33333333-3333-3333-3333-333333333333")

        assert set(snapshot.counts().values()) == {0}


class TestPeople:
    def test_a_member_subject_becomes_the_member_email_in_person_columns(self, url):
        snapshot = read(url)
        decisions = entity(snapshot, "decisions")
        recorded_by = decisions.columns.index("recorded_by")
        author = entity(snapshot, "deliverables").columns.index("author")

        assert decisions.rows[0][recorded_by] == "ana.export@example.com"
        assert entity(snapshot, "deliverables").rows[0][author] == "ana.export@example.com"
        users = {
            row[entity(snapshot, "audit_events").columns.index("user_id")]
            for row in entity(snapshot, "audit_events").rows
        }
        assert "ana.export@example.com" in users

    def test_a_value_that_is_not_a_member_is_kept_as_it_is(self, url):
        decisions = entity(read(url), "decisions")

        assert decisions.rows[0][decisions.columns.index("decided_by")] == NOT_A_MEMBER
        audit = entity(read(url), "audit_events")
        assert NOT_A_MEMBER in {row[audit.columns.index("user_id")] for row in audit.rows}

    def test_the_member_table_has_no_user_id_column_and_the_subject_is_nowhere(self, url):
        snapshot = read(url)

        assert "user_id" not in entity(snapshot, "study_members").columns
        assert AUTH_SUB not in repr(snapshot)

    def test_no_member_subject_of_the_demo_study_survives_either(self, url, seeded):
        with psycopg.connect(url) as conn:
            subjects = [
                r[0]
                for r in conn.execute(
                    "SELECT user_id FROM study_members WHERE study_id = %s AND user_id IS NOT NULL",
                    (STUDY_A,),
                )
            ]
        text = repr(read(url))

        assert subjects
        assert [s for s in subjects if s in text] == []

    def test_ids_used_as_relations_are_kept(self, url, seeded):
        _, _, ids = seeded
        risks = entity(read(url), "risks")

        assert str(risks.rows[0][risks.columns.index("owner_id")]) == ids["member_id"]


class TestOneCoherentSnapshot:
    def test_a_row_committed_after_the_snapshot_began_is_not_seen(self, url):
        with study_snapshot_transaction(url, a_context()) as conn:
            reader = PostgresStudySnapshot(conn, STUDY_A)
            before = reader.read().counts()["projects"]
            with psycopg.connect(url, autocommit=True) as other:
                other.execute(
                    "INSERT INTO projects (study_id, code, name, current_phase) "
                    "VALUES (%s, 'PRY-LATE-001', 'Late (sample)', 0)",
                    (STUDY_A,),
                )
            after = reader.read().counts()["projects"]
        with psycopg.connect(url, autocommit=True) as cleanup:
            cleanup.execute("DELETE FROM projects WHERE code = 'PRY-LATE-001'")

        assert before == after == 8

    def test_the_snapshot_transaction_cannot_write(self, url):
        with pytest.raises(psycopg.errors.ReadOnlySqlTransaction):
            with study_snapshot_transaction(url, a_context()) as conn:
                conn.execute(
                    "INSERT INTO studies (id, name) VALUES (gen_random_uuid(), 'x (sample)')"
                )

    def test_it_runs_under_rls_as_rgb_app_with_the_study_set(self, url):
        with study_snapshot_transaction(url, a_context()) as conn:
            role, study = conn.execute(
                "SELECT current_user, current_setting('app.study_id')"
            ).fetchone()

        assert (role, study) == ("rgb_app", STUDY_A)

    def test_it_is_repeatable_read(self, url):
        with study_snapshot_transaction(url, a_context()) as conn:
            (level,) = conn.execute("SHOW transaction_isolation").fetchone()

        assert level == "repeatable read"

    def test_a_normal_study_transaction_is_not_affected(self, url):
        with study_transaction(url, a_context()) as conn:
            (level,) = conn.execute("SHOW transaction_isolation").fetchone()
            (read_only,) = conn.execute("SHOW transaction_read_only").fetchone()

        assert (level, read_only) == ("read committed", "off")


class TestEveryTableIsDecided:
    def test_every_table_with_a_study_id_is_exported_or_excluded_with_a_reason(self, url):
        with psycopg.connect(url) as conn:
            with_study_id = [
                row[0]
                for row in conn.execute(
                    "SELECT table_name FROM information_schema.columns "
                    "WHERE table_schema = current_schema() AND column_name = 'study_id'"
                )
            ]

        assert unclassified_tables(with_study_id) == set()

    def test_every_listed_table_exists_in_the_schema(self, url):
        with psycopg.connect(url) as conn:
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT table_name FROM information_schema.tables "
                    "WHERE table_schema = current_schema() AND table_type = 'BASE TABLE'"
                )
            }

        assert (set(exported_names()) | set(EXCLUDED_TABLES)) - tables == set()

    def test_the_guard_fails_for_a_table_a_future_migration_adds(self, url):
        with psycopg.connect(url) as conn:
            conn.execute("CREATE TABLE future_thing (study_id uuid)")
            try:
                with_study_id = [
                    row[0]
                    for row in conn.execute(
                        "SELECT table_name FROM information_schema.columns "
                        "WHERE table_schema = current_schema() AND column_name = 'study_id'"
                    )
                ]
            finally:
                conn.rollback()

        assert unclassified_tables(with_study_id) == {"future_thing"}


class TestWithTheConnectionPool:
    """The API reuses pooled connections: the isolation level must not leak to the next use."""

    def test_a_pooled_connection_is_read_only_for_the_export_and_normal_afterwards(self, url):
        from backend.app.shared.db import close_pools, open_pool

        open_pool(url, min_size=1, max_size=1)
        try:
            for _ in range(3):
                assert read(url).counts()["projects"] == 8
                with study_transaction(url, a_context()) as conn:
                    assert conn.execute("SHOW transaction_isolation").fetchone()[0] == (
                        "read committed"
                    )
                    assert conn.execute("SHOW transaction_read_only").fetchone()[0] == "off"
        finally:
            close_pools()

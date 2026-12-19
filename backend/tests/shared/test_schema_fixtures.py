"""The reusable test schema: migrated once per worker, emptied per test, fresh schema isolated."""

import psycopg
import pytest

from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations
from backend.tests.support.database import KEPT_TABLES, truncate_schema

pytestmark = pytest.mark.integration

STUDY = "11111111-1111-1111-1111-111111111111"


def table_names(url):
    with psycopg.connect(url) as conn:
        return {
            row[0]
            for row in conn.execute(
                "SELECT tablename FROM pg_tables WHERE schemaname = current_schema()"
            )
        }


def scalar(url, statement, params=()):
    with psycopg.connect(url) as conn:
        return conn.execute(statement, params).fetchone()[0]


def test_schema_url_is_already_migrated_with_reference_rows_and_no_business_data(schema_url):
    url, _ = schema_url
    migration_count = len(list(MIGRATIONS_DIR.glob("*.sql")))

    assert scalar(url, "SELECT count(*) FROM phase_config") == 8
    assert scalar(url, "SELECT count(*) FROM schema_migrations") == migration_count
    assert scalar(url, "SELECT count(*) FROM studies") == 0
    assert scalar(url, "SELECT count(*) FROM audit_events") == 0


def test_truncate_schema_empties_business_tables_and_keeps_migration_reference_rows(schema_url):
    url, _ = schema_url
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO studies (id, name) VALUES (%s, 'A (sample)')",
            (STUDY,),
        )
        admin.execute(
            "INSERT INTO audit_events (study_id, user_id, entity, entity_id, action) "
            "VALUES (%s, 'demo-user', 'project', 'PRY-EJ-001', 'promote')",
            (STUDY,),
        )

    with psycopg.connect(url) as conn:
        truncate_schema(conn)

    assert scalar(url, "SELECT count(*) FROM studies") == 0
    assert scalar(url, "SELECT count(*) FROM audit_events") == 0
    assert scalar(url, "SELECT count(*) FROM phase_config") == 8
    assert scalar(url, "SELECT count(*) FROM schema_migrations") == len(
        list(MIGRATIONS_DIR.glob("*.sql"))
    )
    assert set(KEPT_TABLES) == {"schema_migrations", "phase_config"}


def test_truncate_schema_leaves_triggers_enabled_and_the_replication_role_at_origin(schema_url):
    url, _ = schema_url
    with psycopg.connect(url) as conn:
        truncate_schema(conn)

        assert conn.execute("SHOW session_replication_role").fetchone()[0] == "origin"
        enabled = [
            row[0]
            for row in conn.execute(
                "SELECT t.tgenabled FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid "
                "WHERE c.relnamespace = current_schema()::regnamespace AND NOT t.tgisinternal"
            )
        ]
        assert enabled and set(enabled) == {"O"}

        with pytest.raises(psycopg.Error, match="immutable"):
            conn.execute("DELETE FROM audit_events")
        conn.rollback()
        with pytest.raises(psycopg.Error, match="immutable"):
            conn.execute("TRUNCATE frozen_versions")


def test_fresh_schema_url_starts_empty_and_accepts_real_migrations(schema_url, fresh_schema_url):
    shared_url, shared_schema = schema_url
    fresh_url, fresh_schema = fresh_schema_url

    assert fresh_schema != shared_schema
    assert "schema_migrations" in table_names(shared_url)
    assert table_names(fresh_url) == set()

    applied = apply_migrations(fresh_url, MIGRATIONS_DIR)

    assert len(applied) == len(list(MIGRATIONS_DIR.glob("*.sql")))
    assert "schema_migrations" in table_names(fresh_url)
    assert scalar(fresh_url, "SELECT count(*) FROM phase_config") == 8

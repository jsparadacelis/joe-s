"""`schema_migrations` is not reachable through Supabase's public REST roles.

Supabase publishes every table in `public` over `/rest/v1` and grants `anon` and `authenticated`
full privileges on it by default. Nobody but the migrator (the owner) may read or write the
control table: deleting a row would make a deploy re-run a migration, and inserting a name would
make it skip one silently.
"""

import psycopg
import pytest
from psycopg import errors

from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations
from backend.tests.support.privileges import (
    create_api_roles,
    current_role,
    drop_api_roles,
    global_privileges_transaction,
    lock_api_roles,
    reset_global_function_defaults,
    unlock_api_roles,
)

pytestmark = pytest.mark.integration

API_ROLES = ("anon", "authenticated")


@pytest.fixture
def supabase_like(fresh_schema_url):
    """A schema where the control table carries Supabase's default grants, then migrated."""
    url, schema = fresh_schema_url
    conn = psycopg.connect(url, autocommit=True)
    lock_api_roles(conn)
    role = None
    try:
        with global_privileges_transaction(conn):
            create_api_roles(conn, API_ROLES)
            role = current_role(conn)
            reset_global_function_defaults(conn, role)
            conn.execute(f"GRANT USAGE ON SCHEMA {schema} TO {', '.join(API_ROLES)}")
        conn.execute(
            "CREATE TABLE schema_migrations ("
            "name text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
        )
        conn.execute(f"GRANT ALL ON schema_migrations TO {', '.join(API_ROLES)}")
        apply_migrations(url, MIGRATIONS_DIR)
        yield url
    finally:
        try:
            if role is not None:
                with global_privileges_transaction(conn):
                    reset_global_function_defaults(conn, role)
                    drop_api_roles(conn, API_ROLES)
        finally:
            unlock_api_roles(conn)
            conn.close()


@pytest.mark.parametrize("role", API_ROLES)
@pytest.mark.parametrize(
    "statement",
    [
        "SELECT name FROM schema_migrations",
        "INSERT INTO schema_migrations (name) VALUES ('999_fake.sql')",
        "DELETE FROM schema_migrations",
    ],
)
def test_api_roles_cannot_touch_the_control_table(supabase_like, role, statement):
    with psycopg.connect(supabase_like) as conn:
        conn.execute(f"SET ROLE {role}")

        with pytest.raises(errors.InsufficientPrivilege):
            conn.execute(statement)


def test_the_control_table_has_row_level_security(supabase_like):
    with psycopg.connect(supabase_like) as conn:
        enabled = conn.execute(
            "SELECT relrowsecurity FROM pg_class "
            "WHERE relname = 'schema_migrations' AND relnamespace = current_schema()::regnamespace"
        ).fetchone()[0]

    assert enabled


def test_the_owner_still_migrates(supabase_like):
    with psycopg.connect(supabase_like) as conn:
        recorded = {r[0] for r in conn.execute("SELECT name FROM schema_migrations")}

    assert recorded == {path.name for path in MIGRATIONS_DIR.glob("*.sql")}
    assert apply_migrations(supabase_like, MIGRATIONS_DIR) == []

"""Cluster-wide roles and default privileges shared by integration tests.

Roles and global `ALTER DEFAULT PRIVILEGES` settings live for the whole database, so fixtures
that change them serialize with each other and with migration 027. The lock order is always
`API_ROLE_LOCK` first (for the fixture lifetime) and `FUNCTION_GRANTS_LOCK` second (only for
short transactions that touch roles or global defaults).
"""

from __future__ import annotations

from contextlib import contextmanager

import psycopg

API_ROLES = ("anon", "authenticated", "service_role")
API_ROLE_LOCK = "rgb_test_api_roles"
# Same key as `pg_advisory_xact_lock(hashtext('rgb_function_grants_027'))` in migration 027.
FUNCTION_GRANTS_LOCK = "rgb_function_grants_027"


def lock_api_roles(conn: psycopg.Connection) -> None:
    conn.execute("SELECT pg_advisory_lock(hashtext(%s))", (API_ROLE_LOCK,)).fetchone()


def unlock_api_roles(conn: psycopg.Connection) -> None:
    conn.execute("SELECT pg_advisory_unlock(hashtext(%s))", (API_ROLE_LOCK,))


@contextmanager
def global_privileges_transaction(conn: psycopg.Connection):
    """Short transaction that serializes global role and default-privilege changes."""
    with conn.transaction():
        conn.execute(
            "SELECT pg_advisory_xact_lock(hashtext(%s))",
            (FUNCTION_GRANTS_LOCK,),
        )
        yield


def create_api_roles(conn: psycopg.Connection, roles=API_ROLES) -> None:
    for role in roles:
        conn.execute(
            f"DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}') "
            f"THEN CREATE ROLE {role} NOLOGIN; END IF; END $$"
        )


def drop_api_roles(conn: psycopg.Connection, roles=API_ROLES) -> None:
    existing = [
        role
        for role in roles
        if conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone()
    ]
    if existing:
        conn.execute(f"DROP OWNED BY {', '.join(existing)}")
        for role in existing:
            conn.execute(f"DROP ROLE {role}")


def current_role(conn: psycopg.Connection) -> str:
    return conn.execute("SELECT current_user").fetchone()[0]


def reset_global_function_defaults(conn: psycopg.Connection, role: str) -> None:
    """Restore PostgreSQL's built-in default (PUBLIC may execute) for the migrator role."""
    for api_role in API_ROLES:
        if conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (api_role,)).fetchone():
            conn.execute(
                f"ALTER DEFAULT PRIVILEGES FOR ROLE {role} "
                f"REVOKE EXECUTE ON FUNCTIONS FROM {api_role}"
            )
    conn.execute(f"ALTER DEFAULT PRIVILEGES FOR ROLE {role} GRANT EXECUTE ON FUNCTIONS TO PUBLIC")

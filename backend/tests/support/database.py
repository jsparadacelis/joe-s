"""Helpers for the test database schemas: URL building and between-test cleanup."""

from __future__ import annotations

import psycopg
from psycopg import sql

# Migration bookkeeping and the reference rows inserted by migration 004 (phase_config).
KEPT_TABLES = ("schema_migrations", "phase_config")


def schema_url_with_search_path(database_url: str, schema: str) -> str:
    separator = "&" if "?" in database_url else "?"
    return f"{database_url}{separator}options=-csearch_path%3D{schema}"


def truncate_schema(conn: psycopg.Connection) -> None:
    """Empty every business table of the current schema, keeping migration reference rows.

    Insert-only tables reject TRUNCATE with `reject_alteration`/audit triggers, so the cleanup
    transaction switches to replica replication role only for its duration. `SET LOCAL` reverts
    at commit and the session role is checked to be back to `origin`.
    """
    conn.rollback()
    with conn.transaction():
        conn.execute("SET LOCAL session_replication_role = replica")
        schema = conn.execute("SELECT current_schema()").fetchone()[0]
        tables = [
            row[0]
            for row in conn.execute(
                "SELECT tablename FROM pg_tables "
                "WHERE schemaname = current_schema() AND tablename <> ALL(%s::text[]) "
                "ORDER BY tablename",
                (list(KEPT_TABLES),),
            )
        ]
        if tables:
            targets = sql.SQL(", ").join(sql.Identifier(schema, table) for table in tables)
            conn.execute(sql.SQL("TRUNCATE TABLE {} RESTART IDENTITY CASCADE").format(targets))
    role = conn.execute("SHOW session_replication_role").fetchone()[0]
    conn.rollback()
    if role != "origin":
        raise RuntimeError(f"cleanup left session_replication_role={role!r}")

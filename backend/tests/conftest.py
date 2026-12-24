import os
import re
import uuid

import psycopg
import pytest
from psycopg import sql

from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations
from backend.tests.support.database import schema_url_with_search_path, truncate_schema

# Migrations create cluster-wide roles; serialize applying them across xdist workers.
MIGRATIONS_LOCK_ID = 0x52474236


@pytest.fixture(autouse=True)
def _no_ai_credentials(monkeypatch):
    """No test may reach the Claude API, even on a machine that has a key (RGB-42)."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")


def _require_database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if not url:
        pytest.skip("DATABASE_URL is not set: integration tests are skipped")
    return url


@pytest.fixture(scope="session")
def _session_database_url():
    return _require_database_url()


@pytest.fixture
def database_url(_session_database_url):
    return _session_database_url


@pytest.fixture(scope="session")
def _worker_schema(_session_database_url):
    """One migrated schema per session and xdist worker, dropped at the end of the session."""
    worker = re.sub(r"\W", "_", os.environ.get("PYTEST_XDIST_WORKER", "master"))
    schema = f"t_{worker}_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(_session_database_url, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    url = schema_url_with_search_path(_session_database_url, schema)
    try:
        with psycopg.connect(_session_database_url, autocommit=True) as lock_conn:
            lock_conn.execute("SELECT pg_advisory_lock(%s)", (MIGRATIONS_LOCK_ID,))
            try:
                apply_migrations(url, MIGRATIONS_DIR)
            finally:
                lock_conn.execute("SELECT pg_advisory_unlock(%s)", (MIGRATIONS_LOCK_ID,))
        yield url, schema
    finally:
        with psycopg.connect(_session_database_url, autocommit=True) as admin:
            admin.execute(
                sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema))
            )


@pytest.fixture(scope="session")
def _cleanup_connection(_worker_schema):
    url, _ = _worker_schema
    conn = psycopg.connect(url)
    try:
        yield conn
    finally:
        conn.close()


@pytest.fixture
def schema_url(_worker_schema, _cleanup_connection):
    """Shared worker schema already migrated once; emptied after each test."""
    url, schema = _worker_schema
    yield url, schema
    truncate_schema(_cleanup_connection)


@pytest.fixture
def fresh_schema_url(_worker_schema, _session_database_url):
    """Empty ephemeral schema for tests that migrate, inspect or alter the schema themselves.

    It depends on `_worker_schema` so the cluster-wide roles exist and the session migration
    finished before a fresh migration runs concurrently in another worker.
    """
    schema = f"t_fresh_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(_session_database_url, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(schema)))
    url = schema_url_with_search_path(_session_database_url, schema)
    try:
        yield url, schema
    finally:
        with psycopg.connect(_session_database_url, autocommit=True) as admin:
            admin.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(schema)))

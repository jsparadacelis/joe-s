"""A migrated schema seeded once for the whole module: the demo study (A) and a second one (B)."""

import uuid

import psycopg
import pytest
from psycopg import sql

from backend.app.shared.demo_data import DEMO_STUDY_ID
from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations
from backend.app.shared.seed_demo import seed_demo
from backend.tests.conftest import MIGRATIONS_LOCK_ID
from backend.tests.support.database import schema_url_with_search_path

STUDY_A = DEMO_STUDY_ID
STUDY_B = "22222222-2222-2222-2222-222222222222"
AUTH_SUB = "6f1c0a52-1111-4aaa-8bbb-000000000001"  # a fictitious Supabase Auth subject
NOT_A_MEMBER = "someone-who-left (sample)"
B_MARKER = "Estudio B confidencial (sample)"


def _insert(conn, statement, params=()):
    return conn.execute(statement, params).fetchone()


def seed_extras(conn) -> dict[str, str]:
    """Rows the demo seed does not create, plus the second study. Returns the ids used."""
    ((project_id,),) = conn.execute(
        "SELECT id::text FROM projects WHERE study_id = %s ORDER BY code LIMIT 1", (STUDY_A,)
    ).fetchall()
    ((member_id,),) = conn.execute(
        "INSERT INTO study_members (study_id, email, role, status, user_id, invited_by) "
        "VALUES (%s, 'ana.export@example.com', 'architect', 'active', %s, 'seed') "
        "RETURNING id::text",
        (STUDY_A, AUTH_SUB),
    ).fetchall()
    conn.execute(
        "INSERT INTO risks (study_id, project_id, kind, status, description, impact, owner_id) "
        "VALUES (%s, %s, 'risk', 'open', 'Retraso de licencia (sample)', 'high', %s)",
        (STUDY_A, project_id, member_id),
    )
    conn.execute(
        "INSERT INTO decisions (study_id, project_id, summary, decided_by, decided_on, "
        "recorded_by) VALUES (%s, %s, 'Fachada ventilada (sample)', %s, '2026-03-01', %s)",
        (STUDY_A, project_id, NOT_A_MEMBER, AUTH_SUB),
    )
    conn.execute(
        "INSERT INTO deliverables (study_id, project_id, name, phase, status, author, "
        "folder_link) VALUES (%s, %s, 'Memoria (sample)', 3, 'draft', %s, "
        "'https://example.test/memoria')",
        (STUDY_A, project_id, AUTH_SUB),
    )
    conn.execute(
        "INSERT INTO plan_templates (study_id, project_type, weeks) "
        "VALUES (%s, 'industrial', '{1,2,3,4,5,6,7}')",
        (STUDY_A,),
    )
    conn.execute(
        "INSERT INTO scale_factors (study_id, scale, factor) VALUES (%s, 'large', 1.25)", (STUDY_A,)
    )
    conn.execute(
        "INSERT INTO scoring_settings (study_id, weights, threshold) VALUES (%s, '{}', 60)",
        (STUDY_A,),
    )
    conn.execute(
        "INSERT INTO audit_events (study_id, user_id, entity, entity_id, action) "
        "VALUES (%s, %s, 'sample', 'x', 'create'), (%s, %s, 'sample', 'y', 'create')",
        (STUDY_A, AUTH_SUB, STUDY_A, NOT_A_MEMBER),
    )
    # Study B: distinguishable data in every kind of table the extras touch.
    conn.execute("INSERT INTO studies (id, name) VALUES (%s, %s)", (STUDY_B, B_MARKER))
    ((b_member,),) = conn.execute(
        "INSERT INTO study_members (study_id, email, role, status, user_id, invited_by) "
        "VALUES (%s, 'b.member@example.test', 'partner', 'active', 'b-sub', 'seed') "
        "RETURNING id::text",
        (STUDY_B,),
    ).fetchall()
    ((b_project,),) = conn.execute(
        "INSERT INTO projects (study_id, code, name, current_phase) "
        "VALUES (%s, 'PRY-B-001', %s, 1) RETURNING id::text",
        (STUDY_B, B_MARKER),
    ).fetchall()
    conn.execute(
        "INSERT INTO risks (study_id, project_id, kind, status, description, impact, owner_id) "
        "VALUES (%s, %s, 'risk', 'open', %s, 'low', %s)",
        (STUDY_B, b_project, B_MARKER, b_member),
    )
    conn.execute(
        "INSERT INTO audit_events (study_id, user_id, entity, entity_id, action) "
        "VALUES (%s, 'b-sub', 'sample', %s, 'create')",
        (STUDY_B, B_MARKER),
    )
    return {"project_id": project_id, "member_id": member_id, "b_project": b_project}


@pytest.fixture(scope="module")
def seeded(_session_database_url):
    """(url, schema, ids): own schema, migrated and seeded once; dropped at the end."""
    schema = f"t_export_{uuid.uuid4().hex[:8]}"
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
        seed_demo(url)
        with psycopg.connect(url, autocommit=True) as admin:
            ids = seed_extras(admin)
        yield url, schema, ids
    finally:
        with psycopg.connect(_session_database_url, autocommit=True) as admin:
            admin.execute(
                sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(schema))
            )

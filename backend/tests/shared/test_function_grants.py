"""Supabase's public API roles cannot execute functions in `public` (SEC-2).

Supabase grants EXECUTE to `anon`, `authenticated` and `service_role` on every new function in
`public`, with matching default privileges for future ones. The migration under test removes
those grants from `resolve_member` and from the auxiliary functions that do not need them, and
changes the migrator's default privileges for functions created later.

The roles are cluster-wide, so every fixture holds the same advisory lock as the SEC-1 test and
drops the simulated Supabase roles when it finishes.
"""

import threading
import uuid
from pathlib import Path

import psycopg
import pytest
from psycopg import errors
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from backend.app.shared.db import identity_transaction, study_transaction
from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations
from backend.app.study.domain.context import RequestContext, Role
from backend.app.study.infrastructure.postgres_members import (
    PostgresMemberResolver,
    PostgresMembers,
)
from backend.tests.support.privileges import (
    API_ROLES,
    create_api_roles,
    current_role,
    drop_api_roles,
    global_privileges_transaction,
    lock_api_roles,
    reset_global_function_defaults,
    unlock_api_roles,
)

pytestmark = pytest.mark.integration

MIGRATION_027 = "027_function_grants.sql"

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
SUB = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"

RESOLVE_MEMBER = "resolve_member(text, text)"
AUXILIARY_FUNCTIONS = (
    "protect_study_table(regclass)",
    "tables_without_rls()",
    "reject_audit_alteration()",
    "reject_alteration()",
    "audit_events_set_created_at()",
)
APP_STUDY_ID = "app_study_id()"
STUDY_ID_ROLES = ("rgb_app", "rgb_api", "rgb_member_resolver")


def migration_subset(directory: Path, predicate) -> Path:
    directory.mkdir(parents=True)
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        if predicate(path.name):
            (directory / path.name).symlink_to(path)
    return directory


def migrate_as_supabase_defaults(url: str, schema: str, tmp_path: Path) -> None:
    pre = migration_subset(tmp_path / "before_027", lambda name: name < MIGRATION_027)
    apply_migrations(url, pre)

    with psycopg.connect(url, autocommit=True) as owner:
        role = current_role(owner)
        with global_privileges_transaction(owner):
            for api_role in API_ROLES:
                owner.execute(f"GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA {schema} TO {api_role}")
                owner.execute(
                    f"ALTER DEFAULT PRIVILEGES FOR ROLE {role} IN SCHEMA {schema} "
                    f"GRANT EXECUTE ON FUNCTIONS TO {api_role}"
                )

    post = migration_subset(tmp_path / "only_027", lambda name: name == MIGRATION_027)
    apply_migrations(url, post)


def has_execute(url: str, role: str, function: str) -> bool:
    with psycopg.connect(url) as conn:
        return conn.execute(
            "SELECT has_function_privilege(%s, %s::regprocedure, 'EXECUTE')",
            (role, function),
        ).fetchone()[0]


def public_has_execute(url: str, function: str) -> bool:
    with psycopg.connect(url) as conn:
        return conn.execute(
            "SELECT EXISTS ("
            "  SELECT 1 FROM pg_proc p, "
            "    aclexplode(coalesce(p.proacl, acldefault('f', p.proowner))) a "
            "  WHERE p.oid = %s::regprocedure "
            "    AND a.grantee = 0 AND a.privilege_type = 'EXECUTE'"
            ")",
            (function,),
        ).fetchone()[0]


def resolve_member_grantees(url: str) -> set[str]:
    with psycopg.connect(url) as conn:
        rows = conn.execute(
            "SELECT coalesce(r.rolname, 'PUBLIC') "
            "FROM pg_proc p, "
            "  aclexplode(coalesce(p.proacl, acldefault('f', p.proowner))) a "
            "LEFT JOIN pg_roles r ON r.oid = a.grantee "
            "WHERE p.oid = %s::regprocedure AND a.privilege_type = 'EXECUTE'",
            (RESOLVE_MEMBER,),
        ).fetchall()
    return {row[0] for row in rows}


@pytest.fixture
def supabase_defaults(fresh_schema_url, tmp_path):
    url, schema = fresh_schema_url
    admin = psycopg.connect(url, autocommit=True)
    lock_api_roles(admin)
    role = None
    try:
        with global_privileges_transaction(admin):
            create_api_roles(admin)
            role = current_role(admin)
            reset_global_function_defaults(admin, role)
            admin.execute(f"GRANT USAGE ON SCHEMA {schema} TO {', '.join(API_ROLES)}")
        migrate_as_supabase_defaults(url, schema, tmp_path)
        yield url, schema
    finally:
        try:
            if role is not None:
                with global_privileges_transaction(admin):
                    reset_global_function_defaults(admin, role)
                    drop_api_roles(admin)
        finally:
            unlock_api_roles(admin)
            admin.close()


@pytest.mark.parametrize("role", API_ROLES)
def test_api_roles_cannot_execute_resolve_member(supabase_defaults, role):
    url, _ = supabase_defaults
    with psycopg.connect(url) as conn:
        conn.execute(f"SET LOCAL ROLE {role}")
        with pytest.raises(errors.InsufficientPrivilege):
            conn.execute("SELECT * FROM resolve_member(%s, %s)", ("ana@example.com", "fake"))


def test_resolve_member_keeps_execute_only_for_the_app_role_and_its_owner(supabase_defaults):
    url, _ = supabase_defaults

    assert not public_has_execute(url, RESOLVE_MEMBER)
    for role in API_ROLES:
        assert not has_execute(url, role, RESOLVE_MEMBER)
    assert has_execute(url, "rgb_app", RESOLVE_MEMBER)
    assert resolve_member_grantees(url) == {"rgb_app", "rgb_member_resolver"}


def test_rgb_app_still_invites_and_activates_a_member(supabase_defaults):
    url, _ = supabase_defaults
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute("INSERT INTO studies (id, name) VALUES (%s, 'Study A (sample)')", (STUDY_A,))

    context = RequestContext(study_id=STUDY_A, user_id="demo-user", role=Role.PARTNER)
    with study_transaction(url, context) as conn:
        PostgresMembers(conn).add(
            study_id=STUDY_A,
            email="ana@example.com",
            role=Role.ARCHITECT,
            qualifications=frozenset(),
            invited_by="demo-user",
        )

    with identity_transaction(url) as conn:
        resolution = PostgresMemberResolver(conn).resolve("ana@example.com", SUB)

    assert resolution is not None
    assert resolution.activated is True
    assert resolution.member.email == "ana@example.com"
    with psycopg.connect(url) as admin:
        stored = admin.execute(
            "SELECT status, user_id FROM study_members WHERE email = 'ana@example.com'"
        ).fetchone()
    assert stored == ("active", SUB)


def test_the_audit_log_still_records_and_stamps_the_date_as_the_app_role(supabase_defaults):
    url, _ = supabase_defaults
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute("INSERT INTO studies (id, name) VALUES (%s, 'Study A (sample)')", (STUDY_A,))

    assert not has_execute(url, "rgb_app", "audit_events_set_created_at()")
    context = RequestContext(study_id=STUDY_A, user_id="demo-user", role=Role.PARTNER)
    with study_transaction(url, context) as conn:
        created_at, is_recent = conn.execute(
            "INSERT INTO audit_events "
            "(study_id, user_id, entity, entity_id, action, created_at) "
            "VALUES (%s, 'demo-user', 'project', 'PRY-EJ-001', 'promote', '2000-01-01') "
            "RETURNING created_at, created_at > now() - interval '1 minute'",
            (STUDY_A,),
        ).fetchone()

    assert created_at.year != 2000
    assert is_recent


def test_the_immutability_triggers_still_fire(supabase_defaults):
    url, _ = supabase_defaults
    with psycopg.connect(url, autocommit=True) as owner:
        with pytest.raises(psycopg.Error, match="immutable"):
            owner.execute("TRUNCATE audit_events")
        with pytest.raises(psycopg.Error, match="immutable"):
            owner.execute("TRUNCATE frozen_versions")


def test_auxiliary_functions_are_not_executable_by_public_or_the_api_roles(supabase_defaults):
    url, _ = supabase_defaults

    for function in AUXILIARY_FUNCTIONS:
        assert not public_has_execute(url, function), function
        for role in API_ROLES:
            assert not has_execute(url, role, function), (role, function)
        assert not has_execute(url, "rgb_app", function), function

    with psycopg.connect(url) as conn:
        conn.execute("SET LOCAL ROLE anon")
        with pytest.raises(errors.InsufficientPrivilege):
            conn.execute("SELECT * FROM tables_without_rls()")


def test_no_function_in_the_schema_is_executable_by_public_or_the_api_roles(supabase_defaults):
    url, _ = supabase_defaults
    with psycopg.connect(url) as conn:
        rows = conn.execute(
            "SELECT p.proname, p.oid::regprocedure::text FROM pg_proc p "
            "JOIN pg_namespace n ON n.oid = p.pronamespace "
            "WHERE n.nspname = current_schema() ORDER BY 1, 2"
        ).fetchall()

    names = {row[0] for row in rows}
    assert names == {
        "app_study_id",
        "audit_events_set_created_at",
        "protect_study_table",
        "reject_alteration",
        "reject_audit_alteration",
        "resolve_member",
        "tables_without_rls",
    }
    for _, function in rows:
        assert not public_has_execute(url, function), function
        for role in API_ROLES:
            assert not has_execute(url, role, function), (role, function)


def test_app_study_id_keeps_execute_for_the_roles_that_use_it(supabase_defaults):
    url, _ = supabase_defaults

    assert not public_has_execute(url, APP_STUDY_ID)
    for role in API_ROLES:
        assert not has_execute(url, role, APP_STUDY_ID)
    for role in STUDY_ID_ROLES:
        assert has_execute(url, role, APP_STUDY_ID)

    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO studies (id, name) VALUES (%s, 'Study A (sample)'), "
            "(%s, 'Study B (sample)')",
            (STUDY_A, STUDY_B),
        )
    context = RequestContext(study_id=STUDY_A, user_id="demo-user", role=Role.PARTNER)
    with study_transaction(url, context) as conn:
        visible = [row[0] for row in conn.execute("SELECT name FROM studies")]
    assert visible == ["Study A (sample)"]

    for role in ("rgb_api", "rgb_member_resolver"):
        with psycopg.connect(url) as conn:
            conn.execute(f"SET LOCAL ROLE {role}")
            conn.execute("SELECT app_study_id()").fetchone()


def test_functions_created_after_the_migration_are_not_exposed(supabase_defaults):
    url, _ = supabase_defaults
    with psycopg.connect(url, autocommit=True) as owner:
        owner.execute("CREATE FUNCTION future_helper() RETURNS integer LANGUAGE sql AS 'SELECT 1'")

    assert not public_has_execute(url, "future_helper()")
    for role in API_ROLES:
        assert not has_execute(url, role, "future_helper()")
        with psycopg.connect(url) as conn:
            conn.execute(f"SET LOCAL ROLE {role}")
            with pytest.raises(errors.InsufficientPrivilege):
                conn.execute("SELECT future_helper()")

    with psycopg.connect(url) as owner:
        assert owner.execute("SELECT future_helper()").fetchone()[0] == 1


@pytest.fixture
def non_superuser_owner(_worker_schema, database_url, tmp_path):
    schema = f"t_sec2_{uuid.uuid4().hex[:8]}"
    owner = f"rgb_sec2_owner_{uuid.uuid4().hex[:8]}"
    admin = psycopg.connect(database_url, autocommit=True)
    lock_api_roles(admin)
    role = None
    try:
        with global_privileges_transaction(admin):
            create_api_roles(admin)
            role = current_role(admin)
            reset_global_function_defaults(admin, role)
            admin.execute(
                f"CREATE ROLE {owner} LOGIN PASSWORD 'sec2-owner' "
                "NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS"
            )
            admin.execute(f"GRANT rgb_app TO {owner} WITH ADMIN OPTION")
            admin.execute(f"GRANT rgb_member_resolver TO {owner} WITH ADMIN OPTION")
            admin.execute(f"CREATE SCHEMA {schema} AUTHORIZATION {owner}")
            admin.execute(f"GRANT USAGE ON SCHEMA {schema} TO {', '.join(API_ROLES)}")

        admin_params = conninfo_to_dict(database_url)
        admin_params["options"] = f"-csearch_path={schema}"
        admin_url = make_conninfo(**admin_params)
        owner_params = dict(admin_params)
        owner_params["user"] = owner
        owner_params["password"] = "sec2-owner"
        owner_url = make_conninfo(**owner_params)

        pre = migration_subset(tmp_path / "before_027", lambda name: name < MIGRATION_027)
        apply_migrations(owner_url, pre)
        with global_privileges_transaction(admin):
            for api_role in API_ROLES:
                admin.execute(f"GRANT EXECUTE ON ALL FUNCTIONS IN SCHEMA {schema} TO {api_role}")
                admin.execute(
                    f"ALTER DEFAULT PRIVILEGES FOR ROLE {owner} IN SCHEMA {schema} "
                    f"GRANT EXECUTE ON FUNCTIONS TO {api_role}"
                )
            # Like Supabase's `postgres`, the migrator is not a superuser and does not inherit
            # the resolver role: it must switch to the function owner to revoke its grants.
            admin.execute(f"REVOKE INHERIT OPTION FOR rgb_member_resolver FROM {owner}")

        post = migration_subset(tmp_path / "only_027", lambda name: name == MIGRATION_027)
        apply_migrations(owner_url, post)
        yield owner_url, admin_url, owner, schema
    finally:
        try:
            admin.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
            with global_privileges_transaction(admin):
                if role is not None:
                    reset_global_function_defaults(admin, role)
                    drop_api_roles(admin)
                owner_exists = admin.execute(
                    "SELECT 1 FROM pg_roles WHERE rolname = %s", (owner,)
                ).fetchone()
                if owner_exists:
                    admin.execute(f"DROP OWNED BY {owner}")
                    admin.execute(f"REVOKE rgb_app FROM {owner}")
                    admin.execute(f"REVOKE rgb_member_resolver FROM {owner}")
                    admin.execute(f"DROP ROLE {owner}")
        finally:
            unlock_api_roles(admin)
            admin.close()


def test_a_second_migration_waits_for_the_global_default_privileges_lock(database_url, tmp_path):
    schema_a = f"t_sec2_lock_a_{uuid.uuid4().hex[:8]}"
    schema_b = f"t_sec2_lock_b_{uuid.uuid4().hex[:8]}"
    admin = psycopg.connect(database_url, autocommit=True)
    lock_api_roles(admin)
    role = None
    holder_started = threading.Event()
    release_holder = threading.Event()
    holder_error = []
    second_result = {}
    second_done = threading.Event()
    holder = None
    second = None
    try:
        for schema in (schema_a, schema_b):
            admin.execute(f"CREATE SCHEMA {schema}")
        with global_privileges_transaction(admin):
            create_api_roles(admin)
            role = current_role(admin)
            reset_global_function_defaults(admin, role)
            for schema in (schema_a, schema_b):
                admin.execute(f"GRANT USAGE ON SCHEMA {schema} TO {', '.join(API_ROLES)}")

        base = conninfo_to_dict(database_url)
        url_a = make_conninfo(**{**base, "options": f"-csearch_path={schema_a}"})
        url_b = make_conninfo(**{**base, "options": f"-csearch_path={schema_b}"})
        pre = migration_subset(tmp_path / "before_027", lambda name: name < MIGRATION_027)
        apply_migrations(url_a, pre)
        apply_migrations(url_b, pre)
        post = migration_subset(tmp_path / "only_027", lambda name: name == MIGRATION_027)
        migration_sql = (MIGRATIONS_DIR / MIGRATION_027).read_text()

        def apply_in_open_transaction():
            try:
                with psycopg.connect(url_a) as conn:
                    with conn.transaction():
                        conn.execute(migration_sql)
                        holder_started.set()
                        release_holder.wait(timeout=15)
            except Exception as exc:  # noqa: BLE001 - reported by the test thread
                holder_error.append(exc)
            finally:
                holder_started.set()

        def apply_in_second_schema():
            try:
                second_result["applied"] = apply_migrations(url_b, post)
            except Exception as exc:  # noqa: BLE001 - reported by the test thread
                second_result["error"] = exc
            finally:
                second_done.set()

        holder = threading.Thread(target=apply_in_open_transaction)
        holder.start()
        assert holder_started.wait(timeout=15)
        assert not holder_error, repr(holder_error[0])

        second = threading.Thread(target=apply_in_second_schema)
        second.start()
        assert not second_done.wait(timeout=1), (
            f"second migration did not wait for the first transaction: {second_result}"
        )

        release_holder.set()
        holder.join(timeout=15)
        second.join(timeout=15)
        assert not holder.is_alive()
        assert not second.is_alive()
        assert not holder_error, repr(holder_error[0])
        assert "error" not in second_result, repr(second_result["error"])
        assert second_result["applied"] == [MIGRATION_027]
    finally:
        release_holder.set()
        for thread in (holder, second):
            if thread is not None:
                thread.join(timeout=15)
        try:
            for schema in (schema_a, schema_b):
                admin.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
            if role is not None:
                with global_privileges_transaction(admin):
                    reset_global_function_defaults(admin, role)
                    drop_api_roles(admin)
        finally:
            unlock_api_roles(admin)
            admin.close()


def test_non_superuser_owner_revokes_resolve_member_with_the_function_owner_role(
    non_superuser_owner,
):
    url, admin_url, owner, _ = non_superuser_owner
    with psycopg.connect(url) as conn:
        is_superuser, function_owner = conn.execute(
            "SELECT (SELECT rolsuper FROM pg_roles WHERE rolname = %s), "
            "(SELECT pg_get_userbyid(proowner) FROM pg_proc "
            " WHERE proname = 'resolve_member' AND pronamespace = current_schema()::regnamespace)",
            (owner,),
        ).fetchone()

    assert is_superuser is False
    assert function_owner == "rgb_member_resolver"
    assert not public_has_execute(url, RESOLVE_MEMBER)
    for role in API_ROLES:
        assert not has_execute(url, role, RESOLVE_MEMBER)
        with psycopg.connect(admin_url) as conn:
            conn.execute(f"SET LOCAL ROLE {role}")
            with pytest.raises(errors.InsufficientPrivilege):
                conn.execute("SELECT * FROM resolve_member('ana@example.com', 'fake')")
    assert has_execute(url, "rgb_app", RESOLVE_MEMBER)

    for function in AUXILIARY_FUNCTIONS:
        assert not public_has_execute(url, function), function
        for role in API_ROLES:
            assert not has_execute(url, role, function), (role, function)
    for role in STUDY_ID_ROLES:
        assert has_execute(url, role, APP_STUDY_ID)

    with psycopg.connect(admin_url) as app:
        app.execute("SET LOCAL ROLE rgb_app")
        assert (
            app.execute("SELECT * FROM resolve_member('ana@example.com', 'fake')").fetchall() == []
        )


def test_non_superuser_owner_does_not_expose_future_functions(non_superuser_owner):
    url, _, _, _ = non_superuser_owner
    with psycopg.connect(url, autocommit=True) as owner:
        owner.execute("CREATE FUNCTION future_helper() RETURNS integer LANGUAGE sql AS 'SELECT 1'")

    assert not public_has_execute(url, "future_helper()")
    for role in API_ROLES:
        assert not has_execute(url, role, "future_helper()")
    with psycopg.connect(url) as owner:
        assert owner.execute("SELECT future_helper()").fetchone()[0] == 1

"""Immutable audit log on real Postgres: insert-only, isolated per study."""

import psycopg
import pytest

from backend.app.audit.domain.event import AuditEvent, Outcome
from backend.app.audit.infrastructure.postgres_audit_log import PostgresAuditLog
from backend.app.shared.db import enter_study, study_transaction
from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations
from backend.app.study.domain.context import RequestContext, Role

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"

API_ROLE = "rgb_api"
IMMUTABLE_TRIGGER = "audit_events_immutable"
DATE_TRIGGER = "audit_events_set_created_at"

BACKDATED_INSERT = (
    "INSERT INTO audit_events (study_id, user_id, entity, entity_id, action, created_at) "
    "VALUES (%s, 'demo-user', 'project', 'PRY-EJ-001', 'promote', '2000-01-01') "
    "RETURNING created_at, created_at > now() - interval '1 minute'"
)


def a_context(study_id):
    return RequestContext(study_id=study_id, user_id="demo-user", role=Role.PARTNER)


def an_event(study_id=STUDY_A, **overrides):
    values = {
        "study_id": study_id,
        "user_id": "demo-user",
        "entity": "project",
        "entity_id": "PRY-EJ-001",
        "action": "promote",
        "old_value": {"phase": 2},
        "new_value": {"phase": 3},
        "version": 1,
    }
    return AuditEvent(**{**values, **overrides})


@pytest.fixture
def url(schema_url):
    url, _ = schema_url
    apply_migrations(url, MIGRATIONS_DIR)
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO studies (id, name) VALUES (%s, 'A (sample)'), (%s, 'B (sample)')",
            (STUDY_A, STUDY_B),
        )
    return url


@pytest.fixture
def stored_event(url):
    with study_transaction(url, a_context(STUDY_A)) as conn:
        PostgresAuditLog(conn).record(an_event())
    return url


class TestRecord:
    def test_stores_who_what_when_before_after_version_and_result(self, stored_event):
        with study_transaction(stored_event, a_context(STUDY_A)) as conn:
            row = conn.execute(
                "SELECT study_id::text, user_id, entity, entity_id, action, version, "
                "old_value, new_value, outcome, created_at IS NOT NULL "
                "FROM audit_events"
            ).fetchone()

        assert row == (
            STUDY_A,
            "demo-user",
            "project",
            "PRY-EJ-001",
            "promote",
            1,
            {"phase": 2},
            {"phase": 3},
            "ok",
            True,
        )

    def test_stores_a_rejected_result(self, url):
        with study_transaction(url, a_context(STUDY_A)) as conn:
            PostgresAuditLog(conn).record(an_event(outcome=Outcome.REJECTED))
            result = conn.execute("SELECT outcome FROM audit_events").fetchone()[0]

        assert result == "rejected"

    def test_event_rolls_back_with_the_business_transaction(self, url):
        with pytest.raises(RuntimeError):
            with study_transaction(url, a_context(STUDY_A)) as conn:
                PostgresAuditLog(conn).record(an_event())
                raise RuntimeError("business change failure")

        with psycopg.connect(url) as admin:
            count = admin.execute("SELECT count(*) FROM audit_events").fetchone()[0]
        assert count == 0


class TestImmutable:
    @pytest.mark.parametrize(
        "statement",
        ["UPDATE audit_events SET action = 'otra'", "DELETE FROM audit_events"],
    )
    def test_app_role_cannot_update_or_delete(self, stored_event, statement):
        with study_transaction(stored_event, a_context(STUDY_A)) as conn:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute(statement)

    def test_app_role_cannot_truncate(self, stored_event):
        with study_transaction(stored_event, a_context(STUDY_A)) as conn:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                conn.execute("TRUNCATE audit_events")

    @pytest.mark.parametrize(
        "statement",
        [
            "UPDATE audit_events SET action = 'otra'",
            "DELETE FROM audit_events",
            "TRUNCATE audit_events",
        ],
    )
    def test_not_even_the_table_owner_can_alter_events(self, stored_event, statement):
        with psycopg.connect(stored_event) as owner:
            with pytest.raises(psycopg.Error, match="immutable"):
                owner.execute(statement)


class TestIsolation:
    def test_study_does_not_see_events_of_another_study(self, stored_event):
        with study_transaction(stored_event, a_context(STUDY_B)) as conn:
            count = conn.execute("SELECT count(*) FROM audit_events").fetchone()[0]

        assert count == 0

    def test_study_cannot_write_events_for_another_study(self, url):
        with study_transaction(url, a_context(STUDY_A)) as conn:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                PostgresAuditLog(conn).record(an_event(study_id=STUDY_B))


class TestEventDate:
    def test_the_app_role_cannot_choose_the_event_date(self, url):
        with study_transaction(url, a_context(STUDY_A)) as conn:
            created_at, is_recent = conn.execute(BACKDATED_INSERT, (STUDY_A,)).fetchone()

        assert created_at.year != 2000
        assert is_recent

    def test_not_even_the_owner_can_choose_the_event_date(self, url):
        with psycopg.connect(url) as owner:
            created_at, is_recent = owner.execute(BACKDATED_INSERT, (STUDY_A,)).fetchone()

        assert created_at.year != 2000
        assert is_recent


@pytest.fixture
def api_connection(url):
    """A connection that behaves as if the API had logged in as `rgb_api`.

    The superuser switches the session to it, so no password is needed. The search_path
    (the test's own schema) is kept.
    """
    with psycopg.connect(url) as conn:
        conn.execute(f"SET SESSION AUTHORIZATION {API_ROLE}")
        yield conn


class TestApiLoginRole:
    def test_the_api_login_role_is_a_plain_member_of_the_app_role(self, url):
        with psycopg.connect(url) as admin:
            row = admin.execute(
                "SELECT rolsuper, rolinherit, rolcanlogin, rolcreaterole, rolcreatedb, "
                "rolbypassrls, pg_has_role(rolname, 'rgb_app', 'MEMBER') "
                "FROM pg_roles WHERE rolname = %s",
                (API_ROLE,),
            ).fetchone()

        assert row == (False, False, True, False, False, False, True)

    def test_the_api_login_role_does_not_own_the_audit_table(self, url):
        with psycopg.connect(url) as admin:
            owner = admin.execute(
                "SELECT pg_get_userbyid(relowner) FROM pg_class "
                "WHERE oid = 'audit_events'::regclass"
            ).fetchone()[0]
            owns_anything = admin.execute(
                "SELECT EXISTS (SELECT 1 FROM pg_class WHERE relowner = %s::regrole)",
                (API_ROLE,),
            ).fetchone()[0]

        assert owner != API_ROLE
        assert not owns_anything

    @pytest.mark.parametrize("as_app_role", [False, True], ids=["login_role", "app_role"])
    @pytest.mark.parametrize(
        "statement",
        [
            f"ALTER TABLE audit_events DISABLE TRIGGER {IMMUTABLE_TRIGGER}",
            f"DROP TRIGGER {IMMUTABLE_TRIGGER} ON audit_events",
            f"ALTER TABLE audit_events DISABLE TRIGGER {DATE_TRIGGER}",
            f"DROP TRIGGER {DATE_TRIGGER} ON audit_events",
            "ALTER TABLE audit_events DISABLE TRIGGER ALL",
        ],
    )
    def test_the_api_login_role_cannot_disable_the_audit_trigger(
        self, api_connection, statement, as_app_role
    ):
        if as_app_role:
            enter_study(api_connection, STUDY_A)

        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            api_connection.execute(statement)

    def test_the_api_login_role_records_events_through_the_normal_api_path(
        self, api_connection, url
    ):
        enter_study(api_connection, STUDY_A)
        PostgresAuditLog(api_connection).record(an_event())
        api_connection.commit()

        with psycopg.connect(url) as admin:
            count = admin.execute("SELECT count(*) FROM audit_events").fetchone()[0]
        assert count == 1

    def test_the_api_login_role_reads_nothing_without_switching_to_the_app_role(
        self, api_connection
    ):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            api_connection.execute("SELECT count(*) FROM audit_events")

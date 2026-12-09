"""RGB-11 (B): the next milestone on real Postgres, with RLS, and migration 020.

- `projects.next_milestone_on date` exists; PostgresLifecycle reads it in `get_project` and writes
  name and date with `set_next_milestone`, touching `updated_at`.
- The service runs end to end: columns and audit in one transaction; another study cannot see or
  change the project (RLS).
- Migration 020 copies the milestone of the phase 1 sheet into the project columns when the project
  has none, and the date when the names match; it never touches frozen versions or `updated_at`.
"""

import shutil
from datetime import date, datetime, timezone

import psycopg
import pytest

from backend.app.access.infrastructure.dev_project_roles import DevProjectRoles
from backend.app.audit.infrastructure.postgres_audit_log import PostgresAuditLog
from backend.app.lifecycle.application.next_milestone_service import NextMilestoneService
from backend.app.lifecycle.domain.errors import ProjectNotFound
from backend.app.lifecycle.domain.next_milestone import NextMilestone
from backend.app.lifecycle.infrastructure.postgres_lifecycle import PostgresLifecycle
from backend.app.shared.db import study_transaction
from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations
from backend.app.study.domain.context import RequestContext, Role

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
PROJECT = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
CODE = "PRY-EJ-001"


def a_context(study_id=STUDY_A, role=Role.DIRECTOR):
    return RequestContext(study_id=study_id, user_id="demo-user", role=role)


def seed(url):
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO studies (id, name) VALUES (%s, 'A (sample)'), (%s, 'B (sample)')",
            (STUDY_A, STUDY_B),
        )
        admin.execute(
            "INSERT INTO projects (id, study_id, code, name, current_phase, updated_at) "
            "VALUES (%s, %s, %s, 'House (sample)', 2, '2026-01-01T00:00:00Z')",
            (PROJECT, STUDY_A, CODE),
        )


@pytest.fixture
def url(schema_url):
    url, _ = schema_url
    apply_migrations(url, MIGRATIONS_DIR)
    seed(url)
    return url


def query(url, sql, params=()):
    with psycopg.connect(url) as admin:
        return admin.execute(sql, params).fetchall()


def service_run(url, method, *args, context=None):
    context = context or a_context()
    with study_transaction(url, context) as conn:
        service = NextMilestoneService(
            PostgresLifecycle(conn), PostgresAuditLog(conn), DevProjectRoles(context)
        )
        return getattr(service, method)(context, CODE, *args)


class TestAdapter:
    def test_reads_the_date_of_the_milestone(self, url):
        query(
            url,
            "UPDATE projects SET next_milestone = 'Review', next_milestone_on = '2026-12-10' "
            "RETURNING id",
        )

        with study_transaction(url, a_context()) as conn:
            project = PostgresLifecycle(conn).get_project(CODE, lock=False)

        assert (project.next_milestone, project.next_milestone_on) == ("Review", date(2026, 12, 10))

    def test_writes_name_and_date_and_touches_updated_at(self, url):
        with study_transaction(url, a_context()) as conn:
            PostgresLifecycle(conn).set_next_milestone(
                PROJECT, NextMilestone("Basic design (sample)", date(2027, 1, 15))
            )

        rows = query(
            url,
            "SELECT next_milestone, next_milestone_on, updated_at > '2026-01-02' FROM projects",
        )
        assert rows == [("Basic design (sample)", date(2027, 1, 15), True)]


class TestServiceEndToEnd:
    def test_changes_and_audits_in_one_transaction(self, url):
        result = service_run(url, "change", "Basic design (sample)", "2027-01-15")

        assert result.error is None
        assert query(url, "SELECT next_milestone, next_milestone_on FROM projects") == [
            ("Basic design (sample)", date(2027, 1, 15))
        ]
        assert query(
            url,
            "SELECT entity, entity_id, action, old_value, new_value, outcome FROM audit_events",
        ) == [
            (
                "project",
                CODE,
                "set_next_milestone",
                {"name": None, "due_on": None},
                {"name": "Basic design (sample)", "due_on": "2027-01-15"},
                "ok",
            )
        ]

    def test_a_refusal_commits_its_audit_and_changes_nothing(self, url):
        result = service_run(
            url, "change", "Review", "2027-01-15", context=a_context(role=Role.ARCHITECT)
        )

        assert result.error.code == "no_authority"
        assert query(url, "SELECT next_milestone FROM projects") == [(None,)]
        assert query(url, "SELECT action, outcome FROM audit_events") == [
            ("set_next_milestone", "rejected")
        ]

    def test_another_study_cannot_see_the_project(self, url):
        with pytest.raises(ProjectNotFound):
            service_run(url, "change", "Review", "2027-01-15", context=a_context(STUDY_B))
        with pytest.raises(ProjectNotFound):
            service_run(url, "read", context=a_context(STUDY_B))

        assert query(url, "SELECT next_milestone FROM projects") == [(None,)]

    def test_the_app_role_cannot_set_a_milestone_on_another_study(self, url):
        """RLS: even a direct update from study B leaves study A's project untouched."""
        with study_transaction(url, a_context(STUDY_B)) as conn:
            PostgresLifecycle(conn).set_next_milestone(
                PROJECT, NextMilestone("Hijack", date(2027, 1, 15))
            )

        assert query(url, "SELECT next_milestone FROM projects") == [(None,)]

    def test_activation_still_needs_only_the_name(self, url):
        query(
            url,
            "UPDATE projects SET active = true, responsible_id = 'demo-user', "
            "next_milestone = 'Review', traffic_light = 'green' RETURNING id",
        )

        assert query(url, "SELECT active, next_milestone_on FROM projects") == [(True, None)]


@pytest.fixture
def before_020(schema_url, tmp_path):
    """The schema as it was up to 019, with a phase 1 sheet holding a milestone."""
    url, _ = schema_url
    for path in sorted(MIGRATIONS_DIR.glob("*.sql")):
        if path.name < "020":
            shutil.copy(path, tmp_path / path.name)
    apply_migrations(url, tmp_path)
    seed(url)
    return url


def add_project(url, project_id, code, phase, milestone=None):
    query(
        url,
        "INSERT INTO projects (id, study_id, code, name, current_phase, next_milestone, "
        "updated_at) VALUES (%s, %s, %s, 'Sample', %s, %s, '2026-01-01T00:00:00Z') RETURNING id",
        (project_id, STUDY_A, code, phase, milestone),
    )


def add_sheet(url, project_id, content):
    query(
        url,
        "INSERT INTO exit_deliverables (study_id, project_id, phase, content) "
        "VALUES (%s, %s, 1, %s::jsonb) RETURNING id",
        (STUDY_A, project_id, psycopg.types.json.Jsonb(content)),
    )


class TestMigration020:
    def test_adds_the_column_as_a_nullable_date(self, url):
        assert query(
            url,
            "SELECT data_type, is_nullable FROM information_schema.columns "
            "WHERE table_name = 'projects' AND column_name = 'next_milestone_on' "
            "AND table_schema = current_schema()",
        ) == [("date", "YES")]

    def test_copies_the_sheet_milestone_when_the_project_has_none(self, before_020):
        add_sheet(
            before_020, PROJECT, {"next_milestone": " Kick-off ", "next_milestone_on": "2026-12-10"}
        )

        apply_migrations(before_020, MIGRATIONS_DIR)

        assert query(
            before_020, "SELECT next_milestone, next_milestone_on, updated_at FROM projects"
        ) == [("Kick-off", date(2026, 12, 10), datetime(2026, 1, 1, tzinfo=timezone.utc))]

    def test_takes_the_date_when_the_names_match(self, before_020):
        query(before_020, "UPDATE projects SET next_milestone = 'Kick-off' RETURNING id")
        add_sheet(
            before_020, PROJECT, {"next_milestone": "Kick-off", "next_milestone_on": "2026-12-10"}
        )

        apply_migrations(before_020, MIGRATIONS_DIR)

        assert query(before_020, "SELECT next_milestone, next_milestone_on FROM projects") == [
            ("Kick-off", date(2026, 12, 10))
        ]

    def test_keeps_a_different_project_milestone_without_a_date(self, before_020):
        query(before_020, "UPDATE projects SET next_milestone = 'Licence' RETURNING id")
        add_sheet(
            before_020, PROJECT, {"next_milestone": "Kick-off", "next_milestone_on": "2026-12-10"}
        )

        apply_migrations(before_020, MIGRATIONS_DIR)

        assert query(before_020, "SELECT next_milestone, next_milestone_on FROM projects") == [
            ("Licence", None)
        ]

    def test_a_sheet_name_without_a_date_is_copied_alone(self, before_020):
        add_sheet(before_020, PROJECT, {"next_milestone": "Kick-off"})

        apply_migrations(before_020, MIGRATIONS_DIR)

        assert query(before_020, "SELECT next_milestone, next_milestone_on FROM projects") == [
            ("Kick-off", None)
        ]

    def test_an_empty_sheet_leaves_the_project_as_it_was(self, before_020):
        add_sheet(before_020, PROJECT, {"sponsor": "Sample"})

        apply_migrations(before_020, MIGRATIONS_DIR)

        assert query(before_020, "SELECT next_milestone, next_milestone_on FROM projects") == [
            (None, None)
        ]

    def test_frozen_versions_are_untouched(self, before_020):
        frozen = {"sheet": {"blocks": [], "next_milestone": "Old"}}
        query(
            before_020,
            "INSERT INTO frozen_versions (study_id, project_id, phase, version, content, "
            "frozen_by) VALUES (%s, %s, 1, 1, %s, 'demo-user') RETURNING id",
            (STUDY_A, PROJECT, psycopg.types.json.Jsonb(frozen)),
        )

        apply_migrations(before_020, MIGRATIONS_DIR)

        assert query(before_020, "SELECT content FROM frozen_versions") == [(frozen,)]

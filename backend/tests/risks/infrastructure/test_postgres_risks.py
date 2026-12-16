"""PostgresRisks (RGB-39) on real Postgres: migration 025, RLS and the adapter.

Names fixed here: `backend.app.risks.infrastructure.postgres_risks.PostgresRisks(conn)`:
- `get_project(code, lock=False) -> RiskProject | None`;
- `list(project_id) -> list[Risk]` in creation order, with `issue_id` filled on a risk that
  became an issue;
- `get(project_id, risk_id, lock=False) -> Risk | None` (also with `issue_id`);
- `add(project_id, risk) -> Risk` with the database id (`ProjectNotFound` if not visible);
- `save(risk)` updates status, description, impact, owner, response, review date, dismissal
  reason and version (never kind, origin or link);
- `is_member(member_id) -> bool`: a non-revoked member of the current study (any text);
- `has_pending_alert(project_id, alert_code) -> bool`: a proposed or open risk of that origin.
Migration `025_risks_issues_decisions.sql`: table `risks` (see docs/plans/RGB-39/plan.md).
"""

import threading
import time
from dataclasses import replace
from datetime import date

import psycopg
import pytest

from backend.app.risks.domain.errors import ProjectNotFound
from backend.app.risks.domain.ports import RiskProject
from backend.app.risks.domain.risk import Impact, Risk, RiskKind, RiskStatus
from backend.app.risks.infrastructure.postgres_risks import PostgresRisks
from backend.app.shared.db import study_transaction
from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations
from backend.app.study.domain.context import RequestContext, Role

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
CODE = "PRY-2026-001"
OTHER_CODE = "PRY-2026-002"
DESCRIPTION = "Retraso en la licencia municipal (sample)"


def a_context(study_id=STUDY_A):
    return RequestContext(study_id=study_id, user_id="demo-user", role=Role.PROJECT_DIRECTOR)


def rows(url, sql, params=()):
    with psycopg.connect(url, autocommit=True) as admin:
        return admin.execute(sql, params).fetchall()


def member(url, study_id, email, status="active"):
    ((member_id,),) = rows(
        url,
        "INSERT INTO study_members (study_id, email, role, status, invited_by) "
        "VALUES (%s, %s, 'architect', %s, 'seed') RETURNING id::text",
        (study_id, email, status),
    )
    return member_id


@pytest.fixture
def url(schema_url):
    url, _ = schema_url
    apply_migrations(url, MIGRATIONS_DIR)
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO studies (id, name) VALUES (%s, 'A (sample)'), (%s, 'B (sample)')",
            (STUDY_A, STUDY_B),
        )
        admin.execute(
            "INSERT INTO projects (study_id, code, name, current_phase) VALUES "
            "(%s, %s, 'House (sample)', 4), (%s, %s, 'Other house (sample)', 4)",
            (STUDY_A, CODE, STUDY_B, OTHER_CODE),
        )
    return url


@pytest.fixture
def owner(url):
    return member(url, STUDY_A, "owner@example.test")


@pytest.fixture
def foreign_owner(url):
    return member(url, STUDY_B, "foreign@example.test")


def project_id(url, code=CODE):
    ((found,),) = rows(url, "SELECT id::text FROM projects WHERE code = %s", (code,))
    return found


def a_risk(owner_id, **changes):
    risk = Risk(
        id="",
        project_id="",
        kind=RiskKind.RISK,
        status=RiskStatus.OPEN,
        description=DESCRIPTION,
        impact=Impact.HIGH,
        owner_id=owner_id,
        response="Pedir cita previa (sample)",
        review_on=date(2027, 1, 15),
        origin_alert=None,
        dismissal_reason=None,
        from_risk_id=None,
        issue_id=None,
        version=1,
    )
    return replace(risk, **changes)


def run(url, action, study_id=STUDY_A):
    with study_transaction(url, a_context(study_id)) as conn:
        return action(PostgresRisks(conn))


def add(url, owner_id, **changes):
    return run(url, lambda repo: repo.add(project_id(url), a_risk(owner_id, **changes)))


def insert_raw(url, values):
    """Admin insert of a row of study A, to test the table constraints directly."""
    columns = ", ".join(values)
    placeholders = ", ".join(["%s"] * len(values))
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            f"INSERT INTO risks (study_id, project_id, {columns}) VALUES ("
            "(SELECT study_id FROM projects WHERE code = %s), "
            f"(SELECT id FROM projects WHERE code = %s), {placeholders})",
            (CODE, CODE, *values.values()),
        )


def raw(owner, **changes):
    """A row of study A owned by `owner`; `changes` may override any column, `owner_id` too."""
    values = {
        "kind": "risk",
        "status": "open",
        "description": DESCRIPTION,
        "impact": "high",
        "owner_id": owner,
        "version": 1,
    }
    values.update(changes)
    return values


class TestMigration:
    def test_the_table_has_forced_rls_with_a_policy(self, url):
        assert rows(url, "SELECT * FROM tables_without_rls()") == []
        assert rows(
            url,
            "SELECT relforcerowsecurity FROM pg_class WHERE relname = 'risks' "
            "AND relnamespace = current_schema()::regnamespace",
        ) == [(True,)]

    def test_a_valid_row_is_accepted(self, url, owner):
        insert_raw(url, raw(owner))

        assert rows(url, "SELECT kind, status, version FROM risks") == [("risk", "open", 1)]

    @pytest.mark.parametrize(
        "changes",
        [
            {"kind": "danger"},
            {"status": "pending"},
            {"impact": "critical"},
            {"description": "  "},
            {"version": 0},
            {"kind": "issue", "status": "proposed"},
            {"kind": "issue", "status": "dismissed", "dismissal_reason": "x"},
            {"status": "open", "owner_id": None},
            {"status": "closed", "owner_id": None},
            {"status": "dismissed", "dismissal_reason": None},
            {"status": "dismissed", "dismissal_reason": "  "},
        ],
    )
    def test_the_rules_are_also_checked_by_the_database(self, url, owner, changes):
        with pytest.raises(psycopg.errors.CheckViolation):
            insert_raw(url, raw(owner, **changes))

    def test_a_proposed_or_dismissed_risk_may_have_no_owner(self, url):
        insert_raw(url, raw(None, status="proposed"))
        insert_raw(url, raw(None, status="dismissed", dismissal_reason="No aplica (sample)"))

        assert len(rows(url, "SELECT id FROM risks")) == 2

    def test_the_owner_is_a_member_of_the_same_study(self, url, foreign_owner):
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            insert_raw(url, raw(foreign_owner))

    def test_only_an_issue_links_to_a_risk_and_only_once(self, url, owner):
        risk = add(url, owner)

        with pytest.raises(psycopg.errors.CheckViolation):
            insert_raw(url, raw(owner, from_risk_id=risk.id))
        insert_raw(url, raw(owner, kind="issue", from_risk_id=risk.id))
        with pytest.raises(psycopg.errors.UniqueViolation):
            insert_raw(url, raw(owner, kind="issue", from_risk_id=risk.id))

    def test_one_pending_risk_per_alert_and_project(self, url, owner):
        insert_raw(url, raw(None, status="proposed", origin_alert="steep_slope"))

        with pytest.raises(psycopg.errors.UniqueViolation):
            insert_raw(url, raw(owner, status="open", origin_alert="steep_slope"))
        insert_raw(
            url,
            raw(None, status="dismissed", origin_alert="steep_slope", dismissal_reason="x"),
        )

    def test_the_api_cannot_delete_a_risk(self, url, owner):
        saved = add(url, owner)

        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with study_transaction(url, a_context()) as conn:
                conn.execute("DELETE FROM risks WHERE id = %s::uuid", (saved.id,))

        assert len(rows(url, "SELECT id FROM risks")) == 1


class TestProject:
    def test_returns_id_code_and_phase(self, url):
        assert run(url, lambda repo: repo.get_project(CODE)) == RiskProject(
            project_id(url), CODE, 4
        )

    def test_unknown_code(self, url):
        assert run(url, lambda repo: repo.get_project("PRY-2026-999")) is None

    def test_another_study_does_not_see_it(self, url):
        assert run(url, lambda repo: repo.get_project(CODE), study_id=STUDY_B) is None

    def test_lock_serializes_concurrent_writers(self, url):
        order = []
        holding = threading.Event()

        def first():
            with study_transaction(url, a_context()) as conn:
                PostgresRisks(conn).get_project(CODE, lock=True)
                holding.set()
                time.sleep(0.5)
                order.append("first commits")

        def second():
            holding.wait()
            with study_transaction(url, a_context()) as conn:
                PostgresRisks(conn).get_project(CODE, lock=True)
                order.append("second locked")

        threads = [threading.Thread(target=first), threading.Thread(target=second)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert order == ["first commits", "second locked"]


class TestRisks:
    def test_add_returns_the_database_id_and_persists_every_field(self, url, owner):
        saved = add(url, owner)

        assert saved.id
        assert saved.project_id == project_id(url)
        assert run(url, lambda repo: repo.get(project_id(url), saved.id)) == saved
        assert rows(
            url,
            "SELECT kind, status, description, impact, owner_id::text, response, review_on, "
            "origin_alert, dismissal_reason, from_risk_id, version FROM risks",
        ) == [
            (
                "risk",
                "open",
                DESCRIPTION,
                "high",
                owner,
                "Pedir cita previa (sample)",
                date(2027, 1, 15),
                None,
                None,
                None,
                1,
            )
        ]

    def test_a_proposal_keeps_its_origin_without_owner(self, url):
        saved = add(url, None, status=RiskStatus.PROPOSED, origin_alert="steep_slope")

        found = run(url, lambda repo: repo.get(project_id(url), saved.id))

        assert (found.status, found.owner_id, found.origin_alert) == (
            RiskStatus.PROPOSED,
            None,
            "steep_slope",
        )

    def test_get_a_risk_of_another_project_is_none(self, url, owner):
        saved = add(url, owner)

        assert run(url, lambda repo: repo.get(project_id(url, OTHER_CODE), saved.id)) is None

    def test_list_is_in_creation_order(self, url, owner):
        first = add(url, owner)
        second = add(url, owner, kind=RiskKind.ISSUE, description="Fuga en cubierta (sample)")

        assert run(url, lambda repo: repo.list(project_id(url))) == [first, second]

    def test_a_risk_that_occurred_shows_its_issue(self, url, owner):
        risk = add(url, owner)
        issue = add(url, owner, kind=RiskKind.ISSUE, from_risk_id=risk.id)
        run(url, lambda repo: repo.save(replace(risk, status=RiskStatus.CLOSED, version=2)))

        listed = run(url, lambda repo: repo.list(project_id(url)))

        assert [(r.id, r.issue_id, r.from_risk_id) for r in listed] == [
            (risk.id, issue.id, None),
            (issue.id, None, risk.id),
        ]
        assert run(url, lambda repo: repo.get(project_id(url), risk.id)).issue_id == issue.id

    def test_save_updates_the_mutable_fields_and_the_timestamp(self, url, owner):
        saved = add(url, None, status=RiskStatus.PROPOSED, origin_alert="steep_slope")
        ((first,),) = rows(url, "SELECT updated_at FROM risks")
        time.sleep(0.05)

        run(
            url,
            lambda repo: repo.save(
                replace(
                    saved,
                    status=RiskStatus.DISMISSED,
                    description="Otra (sample)",
                    impact=Impact.LOW,
                    response=None,
                    review_on=date(2027, 2, 1),
                    dismissal_reason="No aplica (sample)",
                    version=2,
                )
            ),
        )

        found = run(url, lambda repo: repo.get(project_id(url), saved.id))
        assert (
            found.status,
            found.description,
            found.impact,
            found.response,
            found.review_on,
            found.dismissal_reason,
            found.version,
            found.origin_alert,
        ) == (
            RiskStatus.DISMISSED,
            "Otra (sample)",
            Impact.LOW,
            None,
            date(2027, 2, 1),
            "No aplica (sample)",
            2,
            "steep_slope",
        )
        ((second,),) = rows(url, "SELECT updated_at FROM risks")
        assert second > first

    def test_save_sets_the_owner(self, url, owner):
        saved = add(url, None, status=RiskStatus.PROPOSED)

        run(url, lambda repo: repo.save(replace(saved, owner_id=owner, version=2)))

        assert run(url, lambda repo: repo.get(project_id(url), saved.id)).owner_id == owner

    def test_another_study_cannot_create_a_risk(self, url, owner):
        with pytest.raises(ProjectNotFound):
            run(url, lambda repo: repo.add(project_id(url), a_risk(owner)), study_id=STUDY_B)

        assert rows(url, "SELECT count(*) FROM risks") == [(0,)]

    def test_another_study_sees_nothing_and_saves_nothing(self, url, owner):
        saved = add(url, owner)

        assert run(url, lambda repo: repo.list(project_id(url)), study_id=STUDY_B) == []
        assert run(url, lambda repo: repo.get(project_id(url), saved.id), study_id=STUDY_B) is None
        run(
            url,
            lambda repo: repo.save(replace(saved, description="Intruder (sample)")),
            study_id=STUDY_B,
        )
        assert rows(url, "SELECT description FROM risks") == [(DESCRIPTION,)]


class TestMembers:
    def test_an_active_or_invited_member_of_the_study_is_a_member(self, url, owner):
        invited = member(url, STUDY_A, "invited@example.test", status="invited")

        assert run(url, lambda repo: repo.is_member(owner)) is True
        assert run(url, lambda repo: repo.is_member(invited)) is True

    def test_a_revoked_member_is_not(self, url):
        revoked = member(url, STUDY_A, "revoked@example.test", status="revoked")

        assert run(url, lambda repo: repo.is_member(revoked)) is False

    def test_a_member_of_another_study_is_not(self, url, foreign_owner):
        assert run(url, lambda repo: repo.is_member(foreign_owner)) is False

    @pytest.mark.parametrize("member_id", ["member-1", "", "00000000-0000-0000-0000-000000000000"])
    def test_anything_else_is_not(self, url, member_id):
        assert run(url, lambda repo: repo.is_member(member_id)) is False


class TestPendingAlert:
    def test_a_proposed_or_open_risk_of_that_origin_is_pending(self, url, owner):
        add(url, None, status=RiskStatus.PROPOSED, origin_alert="steep_slope")
        add(url, owner, origin_alert="use_mismatch")

        assert run(url, lambda repo: repo.has_pending_alert(project_id(url), "steep_slope"))
        assert run(url, lambda repo: repo.has_pending_alert(project_id(url), "use_mismatch"))

    def test_a_dismissed_or_closed_one_is_not(self, url, owner):
        add(
            url,
            None,
            status=RiskStatus.DISMISSED,
            origin_alert="steep_slope",
            dismissal_reason="x",
        )
        add(url, owner, status=RiskStatus.CLOSED, origin_alert="use_mismatch")

        assert not run(url, lambda repo: repo.has_pending_alert(project_id(url), "steep_slope"))
        assert not run(url, lambda repo: repo.has_pending_alert(project_id(url), "use_mismatch"))

    def test_another_alert_code_is_not(self, url):
        add(url, None, status=RiskStatus.PROPOSED, origin_alert="steep_slope")

        assert not run(url, lambda repo: repo.has_pending_alert(project_id(url), "area_mismatch"))

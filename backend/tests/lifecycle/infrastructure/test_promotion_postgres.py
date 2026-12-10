"""Promotion service end to end on real Postgres with RLS."""

from datetime import datetime, timezone
from unittest.mock import create_autospec

import psycopg
import pytest

from backend.app.access.infrastructure.dev_project_roles import DevProjectRoles
from backend.app.audit.domain.ports import AuditLog
from backend.app.audit.infrastructure.postgres_audit_log import PostgresAuditLog
from backend.app.lifecycle.application.promotion_service import PromotionService
from backend.app.lifecycle.domain.errors import ProjectDiscarded, ProjectNotFound, ProjectPaused
from backend.app.lifecycle.domain.promotion import Action, PromotionOutcome
from backend.app.lifecycle.infrastructure.postgres_lifecycle import PostgresLifecycle
from backend.app.shared.db import study_transaction
from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations
from backend.app.study.domain.context import RequestContext, Role

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
PROJECT = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
CODE = "PRY-EJ-001"


def a_context(study_id=STUDY_A, role=Role.PROJECT_DIRECTOR):
    return RequestContext(study_id=study_id, user_id="demo-user", role=role)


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
            "INSERT INTO projects (id, study_id, code, name, current_phase) "
            "VALUES (%s, %s, %s, 'House (sample)', 2)",
            (PROJECT, STUDY_A, CODE),
        )
        admin.execute(
            "INSERT INTO exit_deliverables (study_id, project_id, phase, content, complete, "
            'approved) VALUES (%s, %s, 2, \'{"titulo": "Brief (sample)"}\', true, true)',
            (STUDY_A, PROJECT),
        )
    return url


def run(url, action, context=None, log=None, clock=None, **kwargs):
    context = context or a_context()
    extra = {} if clock is None else {"clock": clock}
    with study_transaction(url, context) as conn:
        service = PromotionService(
            PostgresLifecycle(conn),
            log or PostgresAuditLog(conn),
            {},
            DevProjectRoles(context),
            **extra,
        )
        return getattr(service, action)(context, CODE, **kwargs)


def query(url, sql):
    with psycopg.connect(url) as admin:
        return admin.execute(sql).fetchall()


class TestRecordedAt:
    """RGB-11 (C): `promotions.created_at` is the instant the service's clock says."""

    def test_the_promotion_is_stamped_with_the_service_clock(self, url):
        moment = datetime(2026, 9, 14, 8, 30, tzinfo=timezone.utc)

        run(url, "promote", clock=lambda: moment)

        assert query(url, "SELECT created_at FROM promotions") == [(moment,)]

    def test_a_hold_decision_is_stamped_too(self, url):
        moment = datetime(2026, 9, 14, 8, 30, tzinfo=timezone.utc)

        run(url, "hold", clock=lambda: moment, reason="Waiting (sample)")

        assert query(url, "SELECT action, created_at FROM promotions") == [("hold", moment)]

    def test_without_a_clock_it_is_now(self, url):
        run(url, "promote")

        assert query(url, "SELECT created_at > now() - interval '1 minute' FROM promotions") == [
            (True,)
        ]


class TestActiveProjectWithoutAStoredTrafficLight:
    def test_it_can_be_promoted(self, url):
        """RGB-11 (C): the light is calculated; the stored column is neither read nor required."""
        query(
            url,
            "UPDATE projects SET active = true, responsible_id = 'demo-user', "
            "next_milestone = 'Brief delivery' WHERE code = 'PRY-EJ-001' RETURNING id",
        )

        transition = run(url, "promote")

        assert (transition.ok, transition.current_phase) == (True, 3)


class TestPromote:
    def test_moves_freezes_records_opens_and_audits_in_one_go(self, url):
        transition = run(url, "promote")

        assert (transition.ok, transition.current_phase, transition.frozen_version) == (True, 3, 1)
        assert query(url, "SELECT current_phase FROM projects") == [(3,)]
        assert query(url, "SELECT phase, version, content FROM frozen_versions") == [
            (2, 1, {"titulo": "Brief (sample)"})
        ]
        assert query(
            url, "SELECT action, from_phase, to_phase, user_id, outcome FROM promotions"
        ) == [("promote", 2, 3, "demo-user", "ok")]
        assert query(url, "SELECT phase FROM exit_deliverables ORDER BY phase") == [(2,), (3,)]
        assert query(
            url,
            "SELECT action, outcome, version, old_value, new_value FROM audit_events",
        ) == [("promote", "ok", 1, {"phase": 2}, {"phase": 3})]

    def test_the_next_promotion_freezes_the_next_version_of_its_own_phase(self, url):
        run(url, "promote")
        with psycopg.connect(url, autocommit=True) as admin:
            admin.execute(
                "UPDATE exit_deliverables SET complete = true, approved = true WHERE phase = 3"
            )

        run(url, "promote")

        assert query(url, "SELECT phase, version FROM frozen_versions ORDER BY phase") == [
            (2, 1),
            (3, 1),
        ]

    def test_promoting_again_the_same_phase_after_a_hold_freezes_version_two(self, url):
        with psycopg.connect(url, autocommit=True) as admin:
            admin.execute(
                "INSERT INTO frozen_versions (study_id, project_id, phase, version, content, "
                "frozen_by) VALUES (%s, %s, 2, 1, '{}', 'demo-user')",
                (STUDY_A, PROJECT),
            )

        transition = run(url, "promote")

        assert transition.frozen_version == 2

    def test_a_failure_halfway_rolls_back_everything(self, url):
        broken = create_autospec(AuditLog, spec_set=True, instance=True)
        broken.record.side_effect = RuntimeError("audit failure")

        with pytest.raises(RuntimeError):
            run(url, "promote", log=broken)

        assert query(url, "SELECT current_phase FROM projects") == [(2,)]
        assert query(url, "SELECT count(*) FROM frozen_versions") == [(0,)]
        assert query(url, "SELECT count(*) FROM promotions") == [(0,)]


class TestRejections:
    def test_without_authority_nothing_changes_but_the_attempt_is_audited(self, url):
        transition = run(url, "promote", a_context(role=Role.ARCHITECT))

        assert transition.ok is False
        assert query(url, "SELECT current_phase FROM projects") == [(2,)]
        assert query(url, "SELECT count(*) FROM frozen_versions") == [(0,)]
        assert query(url, "SELECT action, outcome, new_value FROM audit_events") == [
            ("promote", "rejected", {"error": "no_authority"})
        ]

    def test_incomplete_deliverable_blocks_and_is_audited(self, url):
        with psycopg.connect(url, autocommit=True) as admin:
            admin.execute("UPDATE exit_deliverables SET approved = false")

        transition = run(url, "promote")

        assert transition.error.missing == ["aprobación del entregable"]
        assert query(url, "SELECT current_phase FROM projects") == [(2,)]
        assert query(url, "SELECT outcome FROM audit_events") == [("rejected",)]

    def test_a_paused_project_cannot_be_promoted(self, url):
        with psycopg.connect(url, autocommit=True) as admin:
            admin.execute("UPDATE projects SET paused = true WHERE id = %s", (PROJECT,))

        transition = run(url, "promote")

        assert transition.ok is False
        assert isinstance(transition.error, ProjectPaused)
        assert query(url, "SELECT current_phase FROM projects") == [(2,)]
        assert query(url, "SELECT count(*) FROM frozen_versions") == [(0,)]
        assert query(url, "SELECT action, outcome, new_value FROM audit_events") == [
            ("promote", "rejected", {"error": "project_paused"})
        ]

    def test_another_study_cannot_see_or_promote_the_project(self, url):
        with pytest.raises(ProjectNotFound):
            run(url, "promote", a_context(study_id=STUDY_B))

        assert query(url, "SELECT current_phase FROM projects") == [(2,)]


class TestDiscardedOpportunity:
    """RGB-16 audit fix, end to end: the recorded discard blocks the promotion."""

    def _discard(self, url):
        with psycopg.connect(url, autocommit=True) as admin:
            admin.execute("UPDATE projects SET current_phase = 0 WHERE id = %s", (PROJECT,))
        run(
            url,
            "do_not_pursue",
            a_context(role=Role.PARTNER),
            reason="Budget too low (sample)",
        )

    def test_the_repository_reads_the_successful_decision_and_its_reason(self, url):
        self._discard(url)

        with study_transaction(url, a_context(role=Role.PARTNER)) as conn:
            decision = PostgresLifecycle(conn).discarding_decision(PROJECT)

        assert (decision.action, decision.outcome, decision.reason) == (
            Action.DO_NOT_PURSUE,
            PromotionOutcome.OK,
            "Budget too low (sample)",
        )

    def test_a_discarded_opportunity_cannot_be_promoted(self, url):
        self._discard(url)

        transition = run(url, "promote", a_context(role=Role.PARTNER))

        assert transition.ok is False
        assert isinstance(transition.error, ProjectDiscarded)
        assert "Budget too low (sample)" in transition.error.message
        assert query(url, "SELECT current_phase FROM projects") == [(0,)]
        assert query(url, "SELECT count(*) FROM frozen_versions") == [(0,)]
        assert query(
            url,
            "SELECT action, outcome, new_value FROM audit_events ORDER BY id",
        ) == [
            ("do_not_pursue", "ok", {"phase": 0, "reason": "Budget too low (sample)"}),
            ("promote", "rejected", {"error": "project_discarded"}),
        ]


class TestHoldAndDoNotPursue:
    def test_hold_records_the_reason_without_moving(self, url):
        transition = run(url, "hold", reason="Missing topographic survey")

        assert transition.ok is True
        assert query(url, "SELECT current_phase FROM projects") == [(2,)]
        assert query(url, "SELECT action, reason, to_phase FROM promotions") == [
            ("hold", "Missing topographic survey", None)
        ]

    def test_do_not_pursue_records_the_decision_from_phase_zero(self, url):
        with psycopg.connect(url, autocommit=True) as admin:
            admin.execute("UPDATE projects SET current_phase = 0")

        transition = run(
            url, "do_not_pursue", a_context(role=Role.PARTNER), reason="Below threshold"
        )

        assert transition.ok is True
        assert query(url, "SELECT action, from_phase, reason FROM promotions") == [
            ("do_not_pursue", 0, "Below threshold")
        ]

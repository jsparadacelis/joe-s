"""PromotePackage (RGB-35) wired to the real adapters: the race of two promotions and the
atomicity of a rejection, on real Postgres with RLS.

The wiring mirrors `promote_preliminary_package_unit_of_work`: one study transaction holding the
package adapter, the lifecycle's PromotionService (with VALIDATORS_BY_PHASE) and the audit log.
"""

import threading
from unittest.mock import create_autospec

import psycopg
import pytest
from psycopg.types.json import Jsonb

from backend.app.access.infrastructure.dev_project_roles import DevProjectRoles
from backend.app.audit.infrastructure.postgres_audit_log import PostgresAuditLog
from backend.app.lifecycle.application.promotion_service import PromotionService
from backend.app.lifecycle.application.validators import VALIDATORS_BY_PHASE
from backend.app.lifecycle.domain.ports import DeliverableValidator
from backend.app.lifecycle.infrastructure.postgres_lifecycle import PostgresLifecycle
from backend.app.preliminary.application.promote_package import PromotePackage
from backend.app.preliminary.domain.errors import PackageNotEditable, PromotionRejected
from backend.app.preliminary.infrastructure.postgres_preliminary_packages import (
    PostgresPreliminaryPackages,
)
from backend.app.shared.db import study_transaction
from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations
from backend.app.study.domain.context import RequestContext, Role

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
CODE = "PRY-2026-001"
PACKAGE = {
    "alternatives": ["Rehabilitation (sample)"],
    "target_cost": 250000,
    "materiality_links": ["https://example.test/anteproyecto"],
    "client_approval": {"date": "2026-12-01", "registered_by": "demo-user"},
}
CONTEXT = RequestContext(STUDY_A, "demo-user", Role.PROJECT_DIRECTOR)


@pytest.fixture
def url(schema_url):
    url, _ = schema_url
    apply_migrations(url, MIGRATIONS_DIR)
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute("INSERT INTO studies (id, name) VALUES (%s, 'A (sample)')", (STUDY_A,))
        admin.execute(
            "INSERT INTO projects (study_id, code, name, current_phase) VALUES "
            "(%s, %s, 'House (sample)', 3)",
            (STUDY_A, CODE),
        )
        admin.execute(
            "INSERT INTO preliminary_packages (study_id, project_id, alternatives, target_cost, "
            "materiality_links, client_approval_date, client_approval_registered_by) "
            "SELECT study_id, id, %s, %s, %s, %s, %s FROM projects",
            (
                Jsonb(PACKAGE["alternatives"]),
                PACKAGE["target_cost"],
                Jsonb(PACKAGE["materiality_links"]),
                "2026-12-01",
                "demo-user",
            ),
        )
        admin.execute(
            "INSERT INTO exit_deliverables (study_id, project_id, phase, content) "
            "SELECT study_id, id, 3, '{}'::jsonb FROM projects"
        )
    return url


def rows(url, sql):
    with psycopg.connect(url, autocommit=True) as admin:
        return admin.execute(sql).fetchall()


def audit_rows(url):
    return rows(
        url,
        "SELECT entity, action, outcome, old_value, new_value, version FROM audit_events "
        "ORDER BY created_at, id",
    )


def promote(url, validators=None, audit_class=PostgresAuditLog):
    with study_transaction(url, CONTEXT) as conn:
        audit_log = audit_class(conn)
        roles = DevProjectRoles(CONTEXT)
        return PromotePackage(
            PostgresPreliminaryPackages(conn),
            roles,
            PromotionService(
                PostgresLifecycle(conn),
                audit_log,
                VALIDATORS_BY_PHASE if validators is None else validators,
                roles,
            ),
            audit_log,
        ).execute(CONTEXT, CODE)


class TestSuccess:
    def test_promotes_to_4_and_freezes_one_version_1_of_phase_3(self, url):
        result = promote(url)

        assert result.error is None
        assert (result.transition.previous_phase, result.transition.current_phase) == (3, 4)
        assert rows(url, "SELECT current_phase FROM projects") == [(4,)]
        ((phase, version, content),) = rows(
            url, "SELECT phase, version, content FROM frozen_versions"
        )
        assert (phase, version) == (3, 1)
        assert content == {"preliminary_package": PACKAGE}

    def test_audits_who_what_when_and_the_version(self, url):
        promote(url)

        events = audit_rows(url)
        assert ("project", "promote", "ok", {"phase": 3}, {"phase": 4}, 1) in events
        assert (
            "preliminary_package",
            "freeze",
            "ok",
            {"phase": 3},
            {"frozen_version": 1},
            1,
        ) in events
        assert rows(
            url, "SELECT DISTINCT user_id, entity_id FROM audit_events WHERE outcome = 'ok'"
        ) == [("demo-user", CODE)]


class TestConcurrency:
    def test_two_promotions_at_once_one_wins_and_the_other_is_409(self, url):
        barrier = threading.Barrier(2)
        results = []

        def attempt():
            barrier.wait()
            results.append(promote(url))

        threads = [threading.Thread(target=attempt) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        winners = [r for r in results if r.error is None]
        losers = [r for r in results if r.error is not None]
        assert len(winners) == 1
        assert len(losers) == 1
        assert isinstance(losers[0].error, PackageNotEditable)
        assert rows(url, "SELECT current_phase FROM projects") == [(4,)]
        assert rows(url, "SELECT phase, version FROM frozen_versions") == [(3, 1)]
        assert rows(url, "SELECT count(*) FROM promotions") == [(1,)]
        rejected = [e for e in audit_rows(url) if e[2] == "rejected"]
        assert [(e[0], e[1], e[3], e[4]) for e in rejected] == [
            ("preliminary_package", "promote", {"phase": 4}, {"error": "package_not_editable"})
        ]


class TestAtomicity:
    def test_a_rejection_of_the_promotion_service_leaves_nothing_half_done(self, url):
        validator = create_autospec(DeliverableValidator, spec_set=True, instance=True)
        validator.validate.return_value = ["blocked by a phase 3 validator"]

        with pytest.raises(PromotionRejected) as raised:
            promote(url, validators={3: validator})

        assert raised.value.code == "incomplete_deliverable"
        assert rows(url, "SELECT current_phase FROM projects") == [(3,)]
        assert rows(url, "SELECT count(*) FROM frozen_versions") == [(0,)]
        assert rows(url, "SELECT count(*) FROM promotions") == [(0,)]
        assert rows(url, "SELECT phase, content, complete, approved FROM exit_deliverables") == [
            (3, {}, False, False)
        ]
        assert rows(url, "SELECT count(*) FROM preliminary_packages") == [(1,)]
        assert audit_rows(url) == []

    def test_a_failure_in_the_freeze_audit_rolls_everything_back(self, url):
        class Broken(PostgresAuditLog):
            def record(self, event):
                if event.action == "freeze":
                    raise RuntimeError("audit failure")
                super().record(event)

        with pytest.raises(RuntimeError):
            promote(url, audit_class=Broken)

        assert rows(url, "SELECT current_phase FROM projects") == [(3,)]
        assert rows(url, "SELECT count(*) FROM frozen_versions") == [(0,)]
        assert rows(url, "SELECT count(*) FROM exit_deliverables WHERE phase = 4") == [(0,)]
        assert rows(url, "SELECT phase, content, complete, approved FROM exit_deliverables") == [
            (3, {}, False, False)
        ]
        assert audit_rows(url) == []

    def test_an_incomplete_package_is_rejected_and_audited_without_touching_anything(self, url):
        with psycopg.connect(url, autocommit=True) as admin:
            admin.execute("UPDATE preliminary_packages SET materiality_links = '[]'::jsonb")

        result = promote(url)

        assert result.error.code == "incomplete_deliverable"
        assert result.error.missing == ["Materialidad e imágenes"]
        assert rows(url, "SELECT current_phase FROM projects") == [(3,)]
        assert rows(url, "SELECT count(*) FROM frozen_versions") == [(0,)]
        assert rows(url, "SELECT phase, content, complete, approved FROM exit_deliverables") == [
            (3, {}, False, False)
        ]
        assert audit_rows(url) == [
            (
                "preliminary_package",
                "promote",
                "rejected",
                {"phase": 3},
                {"error": "incomplete_deliverable"},
                None,
            )
        ]

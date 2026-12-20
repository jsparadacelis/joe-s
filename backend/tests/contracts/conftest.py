"""Shared contract tests of the in-memory repositories: the same scenarios run against each fake
and the Postgres adapter it replaces, so the route tests over fakes rely on real behaviour.

The `backend` fixture is parametrized: `fake` builds the adapters over a `FakeDatabase`;
`postgres` seeds the migrated worker schema as the owner and opens every unit of work with
`study_transaction`, so row-level security applies exactly as in a request.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
import pytest

from backend.app.access.infrastructure.postgres_project_members import PostgresProjectMembers
from backend.app.audit.infrastructure.postgres_audit_log import PostgresAuditLog
from backend.app.briefing.infrastructure.postgres_briefs import PostgresBriefs
from backend.app.changes.infrastructure.postgres_change_requests import (
    PostgresChangeRequests,
    PostgresDeliverableDirectory,
)
from backend.app.deliverables.infrastructure.postgres_deliverables import PostgresDeliverables
from backend.app.lifecycle.infrastructure.postgres_lifecycle import PostgresLifecycle
from backend.app.municipal.infrastructure.postgres_municipal import PostgresMunicipal
from backend.app.opportunity.infrastructure.postgres_plan_settings import PostgresPlanSettings
from backend.app.opportunity.infrastructure.postgres_project_plans import PostgresProjectPlans
from backend.app.opportunity.infrastructure.postgres_scoring import (
    PostgresScorings,
    PostgresScoringSettings,
)
from backend.app.preliminary.infrastructure.postgres_preliminary_packages import (
    PostgresPreliminaryPackages,
)
from backend.app.risks.infrastructure.postgres_decisions import PostgresDecisions
from backend.app.risks.infrastructure.postgres_risks import PostgresRisks
from backend.app.risks.infrastructure.technical_data_alerts import TechnicalDataAlerts
from backend.app.shared.db import study_transaction
from backend.app.study.domain.context import RequestContext, Role
from backend.app.technical_data.infrastructure.postgres_technical_data import (
    PostgresTechnicalData,
)
from backend.app.timing.infrastructure.postgres_pauses import PostgresPauses
from backend.tests.support.fake_documents import (
    FakeChangeRequests,
    FakeDeliverableDirectory,
    FakeDeliverables,
)
from backend.tests.support.fake_municipal import FakeMunicipal, FakePauses
from backend.tests.support.fake_opportunity import (
    FakePlanSettings,
    FakeProjectPlans,
    FakeScorings,
    FakeScoringSettings,
)
from backend.tests.support.fake_risks import (
    FakeDecisions,
    FakeRisks,
    FakeTechnicalDataAlerts,
)
from backend.tests.support.in_memory import (
    FakeAuditLog,
    FakeBriefs,
    FakeDatabase,
    FakeLifecycle,
    FakePreliminaryPackages,
    FakeProjectRoleReader,
    FakeTechnicalData,
    RowRefused,
)

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
USER = "sample-user"

# Repository name -> (fake built over a database and a study, Postgres adapter over a connection).
ADAPTERS: dict[str, tuple[Any, Any]] = {
    "audit": (FakeAuditLog, PostgresAuditLog),
    "briefs": (FakeBriefs, PostgresBriefs),
    "packages": (FakePreliminaryPackages, PostgresPreliminaryPackages),
    "lifecycle": (FakeLifecycle, PostgresLifecycle),
    "technical_data": (FakeTechnicalData, PostgresTechnicalData),
    "roles": (FakeProjectRoleReader, PostgresProjectMembers),
    "scorings": (FakeScorings, PostgresScorings),
    "scoring_settings": (FakeScoringSettings, PostgresScoringSettings),
    "plan_settings": (FakePlanSettings, PostgresPlanSettings),
    "project_plans": (FakeProjectPlans, PostgresProjectPlans),
    "deliverables": (FakeDeliverables, PostgresDeliverables),
    "directory": (FakeDeliverableDirectory, PostgresDeliverableDirectory),
    "change_requests": (FakeChangeRequests, PostgresChangeRequests),
    "risks": (FakeRisks, PostgresRisks),
    "decisions": (FakeDecisions, PostgresDecisions),
    "alerts": (FakeTechnicalDataAlerts, TechnicalDataAlerts),
    "municipal": (FakeMunicipal, PostgresMunicipal),
    "pauses": (FakePauses, PostgresPauses),
}


class Repositories:
    """The adapters of one unit of work, by name (`repos.briefs`, `repos.lifecycle`...)."""

    def __init__(self, build: Any) -> None:
        self._build = build

    def __getattr__(self, name: str) -> Any:
        return self._build(name)


class FakeBackend:
    name = "fake"
    refused = RowRefused

    def __init__(self) -> None:
        self.db = FakeDatabase()
        self.db.add_study(STUDY_A, "A (sample)")
        self.db.add_study(STUDY_B, "B (sample)")

    def add_project(self, study_id: str, code: str, *, phase: int = 0) -> str:
        return self.db.add_project(study_id, code, phase=phase).id

    def add_opportunity(self, study_id: str, code: str, project_type: str = "industrial") -> str:
        from backend.tests.support.fake_opportunity import add_opportunity

        return add_opportunity(self.db, study_id, code, project_type=project_type).id

    def add_member(self, study_id: str, status: str = "active") -> str:
        return self.db.add_member(study_id, status)

    def assign(self, study_id: str, project_id: str, user_id: str, role: str) -> None:
        from backend.app.access.domain.project_roles import ProjectRole

        current = self.db.project_roles.get((project_id, user_id), frozenset())
        self.db.project_roles[(project_id, user_id)] = current | {ProjectRole(role)}

    def audit_entities(self) -> list[tuple[str, str, str]]:
        return [(e.study_id, e.entity, e.action) for e in self.db.audit_events]

    @contextmanager
    def unit(self, study_id: str) -> Iterator[Repositories]:
        with self.db.transaction() as tx:
            yield Repositories(lambda name: ADAPTERS[name][0](tx, study_id))


class PostgresBackend:
    name = "postgres"
    # A composite foreign key to the project of another study, or a row-level security check.
    refused = (psycopg.errors.IntegrityError, psycopg.errors.InsufficientPrivilege)

    def __init__(self, url: str) -> None:
        self.url = url
        self._admin(
            "INSERT INTO studies (id, name) VALUES (%s, 'A (sample)'), (%s, 'B (sample)')",
            (STUDY_A, STUDY_B),
        )

    def _admin(self, sql: str, params: tuple = ()) -> list[tuple]:
        with psycopg.connect(self.url, autocommit=True) as admin:
            cursor = admin.execute(sql, params)
            return cursor.fetchall() if cursor.description else []

    def add_project(self, study_id: str, code: str, *, phase: int = 0) -> str:
        ((project_id,),) = self._admin(
            "INSERT INTO projects (study_id, code, name, current_phase) "
            "VALUES (%s, %s, 'House (sample)', %s) RETURNING id::text",
            (study_id, code, phase),
        )
        return project_id

    def add_opportunity(self, study_id: str, code: str, project_type: str = "industrial") -> str:
        project_id = self.add_project(study_id, code)
        self._admin(
            "INSERT INTO opportunities (study_id, project_id, client, location, project_type) "
            "VALUES (%s, %s, 'Client (sample)', 'Town (sample)', %s)",
            (study_id, project_id, project_type),
        )
        return project_id

    def add_member(self, study_id: str, status: str = "active") -> str:
        ((member_id,),) = self._admin(
            "INSERT INTO study_members (study_id, email, role, status, invited_by) "
            "VALUES (%s, 'member-' || gen_random_uuid() || '@example.test', 'architect', %s, "
            "'sample-admin') RETURNING id::text",
            (study_id, status),
        )
        return member_id

    def assign(self, study_id: str, project_id: str, user_id: str, role: str) -> None:
        rows = self._admin(
            "SELECT id::text FROM study_members WHERE study_id = %s AND user_id = %s",
            (study_id, user_id),
        )
        if rows:
            ((member_id,),) = rows
        else:
            ((member_id,),) = self._admin(
                "INSERT INTO study_members (study_id, user_id, email, role, status, invited_by) "
                "VALUES (%s, %s, %s, 'architect', 'active', 'sample-admin') RETURNING id::text",
                (study_id, user_id, f"{user_id}-{study_id[:4]}@example.test"),
            )
        self._admin(
            "INSERT INTO project_members (study_id, project_id, member_id, role, assigned_by) "
            "VALUES (%s, %s, %s, %s, 'sample-admin')",
            (study_id, project_id, member_id, role),
        )

    def audit_entities(self) -> list[tuple[str, str, str]]:
        return self._admin(
            "SELECT study_id::text, entity, action FROM audit_events ORDER BY created_at, id"
        )

    @contextmanager
    def unit(self, study_id: str) -> Iterator[Repositories]:
        context = RequestContext(study_id, USER, Role.PARTNER)
        with study_transaction(self.url, context) as conn:
            yield Repositories(lambda name: ADAPTERS[name][1](conn))


@pytest.fixture(params=["fake", "postgres"])
def backend(request):
    if request.param == "fake":
        return FakeBackend()
    url, _ = request.getfixturevalue("schema_url")
    return PostgresBackend(url)

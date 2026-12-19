"""Builds the FastAPI app with the real routes and use cases over the in-memory repositories.

The dependency overrides replace the Postgres composition roots of `api.dependencies`, keeping
the same use case graph, transaction-per-request and study-scoped adapters. Tests write the
arrange as domain entities in `FakeDatabase` instead of seeding Postgres with SQL.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any

from fastapi.testclient import TestClient

from backend.app.access.infrastructure.dev_project_roles import DevProjectRoles
from backend.app.api import dependencies as deps
from backend.app.api.main import create_app
from backend.app.audit.domain.ports import AuditLog
from backend.app.briefing.application.get_brief import GetBrief
from backend.app.briefing.application.promote_brief import PromoteBrief
from backend.app.briefing.application.update_brief import UpdateBrief
from backend.app.lifecycle.application.promotion_service import PromotionService
from backend.app.lifecycle.application.validators import VALIDATORS_BY_PHASE
from backend.app.opportunity.application.plan_settings import PlanSettingsService
from backend.app.opportunity.application.scoring import (
    ScoringService,
    ScoringSettingsService,
)
from backend.app.opportunity.application.start_project import ProjectPlanReader, StartProject
from backend.app.preliminary.application.get_package import GetPackage
from backend.app.preliminary.application.promote_package import PromotePackage
from backend.app.preliminary.application.update_package import UpdatePackage
from backend.app.shared.config import Settings
from backend.app.study.domain.context import RequestContext
from backend.tests.support.fake_opportunity import (
    FakePlanSettings,
    FakeProjectPlans,
    FakeScorings,
    FakeScoringSettings,
)
from backend.tests.support.in_memory import (
    FakeAuditLog,
    FakeBriefs,
    FakeDatabase,
    FakeLifecycle,
    FakePreliminaryPackages,
    FakeProjectRoleReader,
    FakeTechnicalData,
)

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
USER = "demo-user"


def roles_for(db: FakeDatabase, settings: Settings, context: RequestContext) -> Any:
    if settings.auth_mode == "dev":
        return DevProjectRoles(context)
    return FakeProjectRoleReader(db, context.study_id)


# Any route whose unit of work is not overridden fails loudly instead of reaching a database.
UNREACHABLE_DATABASE_URL = "postgresql://in-memory.invalid:1/none"

# One app per distinct settings, reused across tests: FastAPI builds the routes of every
# included router on the first request of each app (~0.5 s), which dominated these tests.
_apps: dict[str, Any] = {}


def fake_client(
    db: FakeDatabase,
    **settings_overrides: Any,
) -> TestClient:
    """App over the fake database, in dev mode by default (the caller is a partner of study A
    unless the test says otherwise).

    The app is cached by its settings and its dependency overrides are reinstalled on every call,
    so the returned client always works over `db`.
    """
    configured = Settings(
        _env_file=None,
        **{
            "database_url": UNREACHABLE_DATABASE_URL,
            "dev_study_id": STUDY_A,
            "dev_role": "partner",
            "dev_user_id": "sample-user",
            **settings_overrides,
        },
    )
    key = configured.model_dump_json()
    app = _apps.get(key)
    if app is None:
        app = _apps[key] = create_app(configured)
    app.dependency_overrides.clear()
    _FakeComposer(db, configured).install(app)
    return TestClient(app)


class _FakeComposer:
    def __init__(self, db: FakeDatabase, settings: Settings) -> None:
        self.db = db
        self.settings = settings

    def _promotion(
        self, tx: FakeDatabase, settings: Settings, context: RequestContext, audit_log: AuditLog
    ) -> PromotionService:
        return PromotionService(
            FakeLifecycle(tx, context.study_id),
            audit_log,
            VALIDATORS_BY_PHASE,
            roles_for(tx, settings, context),
        )

    def install(self, app: Any) -> None:
        settings = self.settings
        overrides = app.dependency_overrides
        overrides[deps.get_settings] = lambda: settings

        def brief_reader() -> Any:
            @contextmanager
            def open_unit(context: RequestContext):
                with self.db.transaction() as tx:
                    yield GetBrief(
                        FakeBriefs(tx, context.study_id),
                        FakeTechnicalData(tx, context.study_id),
                        roles_for(tx, settings, context),
                    )

            return open_unit

        def brief_writer() -> Any:
            @contextmanager
            def open_unit(context: RequestContext):
                with self.db.transaction() as tx:
                    yield UpdateBrief(
                        FakeBriefs(tx, context.study_id),
                        FakeTechnicalData(tx, context.study_id),
                        roles_for(tx, settings, context),
                        FakeAuditLog(tx, context.study_id),
                    )

            return open_unit

        def brief_promoter() -> Any:
            @contextmanager
            def open_unit(context: RequestContext):
                with self.db.transaction() as tx:
                    audit_log = FakeAuditLog(tx, context.study_id)
                    roles = roles_for(tx, settings, context)
                    yield PromoteBrief(
                        FakeBriefs(tx, context.study_id),
                        FakeTechnicalData(tx, context.study_id),
                        roles,
                        PromotionService(
                            FakeLifecycle(tx, context.study_id),
                            audit_log,
                            VALIDATORS_BY_PHASE,
                            roles,
                        ),
                        audit_log,
                    )

            return open_unit

        def package_reader() -> Any:
            @contextmanager
            def open_unit(context: RequestContext):
                with self.db.transaction() as tx:
                    yield GetPackage(
                        FakePreliminaryPackages(tx, context.study_id),
                        roles_for(tx, settings, context),
                    )

            return open_unit

        def package_writer() -> Any:
            @contextmanager
            def open_unit(context: RequestContext):
                with self.db.transaction() as tx:
                    yield UpdatePackage(
                        FakePreliminaryPackages(tx, context.study_id),
                        roles_for(tx, settings, context),
                        FakeAuditLog(tx, context.study_id),
                    )

            return open_unit

        def package_promoter() -> Any:
            @contextmanager
            def open_unit(context: RequestContext):
                with self.db.transaction() as tx:
                    audit_log = FakeAuditLog(tx, context.study_id)
                    roles = roles_for(tx, settings, context)
                    yield PromotePackage(
                        FakePreliminaryPackages(tx, context.study_id),
                        roles,
                        PromotionService(
                            FakeLifecycle(tx, context.study_id),
                            audit_log,
                            VALIDATORS_BY_PHASE,
                            roles,
                        ),
                        audit_log,
                    )

            return open_unit

        def scoring_service() -> Any:
            @contextmanager
            def open_unit(context: RequestContext):
                with self.db.transaction() as tx:
                    yield ScoringService(
                        FakeScorings(tx, context.study_id),
                        FakeScoringSettings(tx, context.study_id),
                        FakeAuditLog(tx, context.study_id),
                    )

            return open_unit

        def scoring_settings_service() -> Any:
            @contextmanager
            def open_unit(context: RequestContext):
                with self.db.transaction() as tx:
                    yield ScoringSettingsService(
                        FakeScoringSettings(tx, context.study_id),
                        FakeAuditLog(tx, context.study_id),
                    )

            return open_unit

        def start_project_service() -> Any:
            @contextmanager
            def open_unit(context: RequestContext):
                with self.db.transaction() as tx:
                    audit_log = FakeAuditLog(tx, context.study_id)
                    yield StartProject(
                        FakeProjectPlans(tx, context.study_id),
                        FakeScorings(tx, context.study_id),
                        self._promotion(tx, settings, context, audit_log),
                        audit_log,
                    )

            return open_unit

        def plan_reader() -> Any:
            @contextmanager
            def open_unit(context: RequestContext):
                with self.db.transaction() as tx:
                    yield ProjectPlanReader(FakeProjectPlans(tx, context.study_id))

            return open_unit

        def plan_settings_service() -> Any:
            @contextmanager
            def open_unit(context: RequestContext):
                with self.db.transaction() as tx:
                    yield PlanSettingsService(
                        FakePlanSettings(tx, context.study_id),
                        FakeAuditLog(tx, context.study_id),
                    )

            return open_unit

        def promotion_unit() -> Any:
            @contextmanager
            def open_unit(context: RequestContext):
                with self.db.transaction() as tx:
                    yield self._promotion(tx, settings, context, FakeAuditLog(tx, context.study_id))

            return open_unit

        overrides[deps.scoring_unit_of_work] = scoring_service
        overrides[deps.scoring_settings_unit_of_work] = scoring_settings_service
        overrides[deps.start_project_unit_of_work] = start_project_service
        overrides[deps.project_plan_unit_of_work] = plan_reader
        overrides[deps.plan_unit_of_work] = plan_settings_service
        overrides[deps.unit_of_work] = promotion_unit
        overrides[deps.brief_unit_of_work] = brief_reader
        overrides[deps.update_brief_unit_of_work] = brief_writer
        overrides[deps.promote_brief_unit_of_work] = brief_promoter
        overrides[deps.preliminary_package_unit_of_work] = package_reader
        overrides[deps.update_preliminary_package_unit_of_work] = package_writer
        overrides[deps.promote_preliminary_package_unit_of_work] = package_promoter

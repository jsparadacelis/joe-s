"""Builds the FastAPI app with the real routes and use cases over the in-memory repositories.

The dependency overrides replace the Postgres composition roots of `api.dependencies`, keeping
the same use case graph, transaction-per-request and study-scoped adapters. Tests write the
arrange as domain entities in `FakeDatabase` instead of seeding Postgres with SQL.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from functools import partial
from typing import Any

from fastapi.testclient import TestClient

from backend.app.access.infrastructure.dev_project_roles import DevProjectRoles
from backend.app.api import dependencies as deps
from backend.app.api.main import create_app
from backend.app.briefing.application.get_brief import GetBrief
from backend.app.briefing.application.promote_brief import PromoteBrief
from backend.app.briefing.application.update_brief import UpdateBrief
from backend.app.changes.application.create_change_request import CreateChangeRequest
from backend.app.changes.application.edit_change_request import EditChangeRequest
from backend.app.changes.application.list_change_requests import ListChangeRequests
from backend.app.changes.application.transition_change_request import TransitionChangeRequest
from backend.app.deliverables.application.create_deliverable import CreateDeliverable
from backend.app.deliverables.application.edit_deliverable import EditDeliverable
from backend.app.deliverables.application.list_deliverables import ListDeliverables
from backend.app.deliverables.application.transition_deliverable import TransitionDeliverable
from backend.app.export.application.export_project_sheet import ExportProjectSheet
from backend.app.export.application.export_study import ExportStudy
from backend.app.export.infrastructure.pdf_sheet import FpdfSheetRenderer
from backend.app.lifecycle.application.promotion_service import PromotionService
from backend.app.lifecycle.application.validators import VALIDATORS_BY_PHASE
from backend.app.municipal.application.correct_requirement import CorrectRequirement
from backend.app.municipal.application.get_municipal_procedure import GetMunicipalProcedure
from backend.app.municipal.application.grant_license import GrantLicense
from backend.app.municipal.application.present_procedure import PresentProcedure
from backend.app.municipal.application.register_requirement import RegisterRequirement
from backend.app.municipal.application.toggle_requirement_task import ToggleRequirementTask
from backend.app.opportunity.application.plan_settings import PlanSettingsService
from backend.app.opportunity.application.scoring import (
    ScoringService,
    ScoringSettingsService,
)
from backend.app.opportunity.application.start_project import ProjectPlanReader, StartProject
from backend.app.preliminary.application.get_package import GetPackage
from backend.app.preliminary.application.promote_package import PromotePackage
from backend.app.preliminary.application.update_package import UpdatePackage
from backend.app.risks.application.create_risk import CreateRisk
from backend.app.risks.application.edit_risk import EditRisk
from backend.app.risks.application.list_decisions import ListDecisions
from backend.app.risks.application.list_risks import ListRisks
from backend.app.risks.application.propose_risk_from_alert import ProposeRiskFromAlert
from backend.app.risks.application.record_decision import RecordDecision
from backend.app.risks.application.transition_risk import TransitionRisk
from backend.app.shared.config import Settings
from backend.app.study.domain.context import RequestContext
from backend.app.tasks.application.clock import utc_now
from backend.app.tasks.application.commit_task import CommitTask
from backend.app.tasks.application.create_task import CreateTask
from backend.app.tasks.application.edit_task import EditTask
from backend.app.tasks.application.edit_wip_limit import EditWipLimit
from backend.app.tasks.application.list_tasks import ListTasks
from backend.app.tasks.application.record_miss_cause import RecordMissCause
from backend.app.tasks.application.transition_task import TransitionTask
from backend.app.tasks.application.withdraw_commitment import WithdrawCommitment
from backend.tests.support.fake_documents import (
    FakeChangeRequests,
    FakeDeliverableDirectory,
    FakeDeliverables,
)
from backend.tests.support.fake_export import FakeSheetReader, FakeStudySnapshot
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
from backend.tests.support.fake_tasks import FakeTasks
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
    *,
    clock: Callable[[], Any] | None = None,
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
    # A clock is per-client state: each distinct clock needs its own overrides.
    key = configured.model_dump_json() + ("" if clock is None else f"|clock:{id(clock)}")
    app = _apps.get(key)
    if app is None:
        app = _apps[key] = create_app(configured)
    app.dependency_overrides.clear()
    _FakeComposer(db, configured, clock).install(app)
    return TestClient(app)


class _FakeComposer:
    """Each override mirrors its composition root in `api.dependencies`: one transaction of
    the fake database per request and the same use case over the study-scoped fakes."""

    def __init__(
        self, db: FakeDatabase, settings: Settings, clock: Callable[[], Any] | None = None
    ) -> None:
        self.db = db
        self.settings = settings
        self.clock = clock

    def _override(self, app: Any, dependency: Any, build: Callable[[Ports], Any]) -> None:
        def provider() -> Any:
            @contextmanager
            def open_unit(context: RequestContext) -> Iterator[Any]:
                with self.db.transaction() as tx:
                    yield build(Ports(tx, self.settings, context, self.clock))

            return open_unit

        app.dependency_overrides[dependency] = provider

    def install(self, app: Any) -> None:
        settings = self.settings
        app.dependency_overrides[deps.get_settings] = lambda: settings
        wire = partial(self._override, app)

        wire(deps.brief_unit_of_work, lambda p: GetBrief(p.briefs, p.technical_data, p.roles))
        wire(
            deps.update_brief_unit_of_work,
            lambda p: UpdateBrief(p.briefs, p.technical_data, p.roles, p.audit),
        )
        wire(
            deps.promote_brief_unit_of_work,
            lambda p: PromoteBrief(p.briefs, p.technical_data, p.roles, p.promotion, p.audit),
        )
        wire(deps.preliminary_package_unit_of_work, lambda p: GetPackage(p.packages, p.roles))
        wire(
            deps.update_preliminary_package_unit_of_work,
            lambda p: UpdatePackage(p.packages, p.roles, p.audit),
        )
        wire(
            deps.promote_preliminary_package_unit_of_work,
            lambda p: PromotePackage(p.packages, p.roles, p.promotion, p.audit),
        )
        wire(
            deps.scoring_unit_of_work,
            lambda p: ScoringService(p.scorings, p.scoring_settings, p.audit),
        )
        wire(
            deps.scoring_settings_unit_of_work,
            lambda p: ScoringSettingsService(p.scoring_settings, p.audit),
        )
        wire(
            deps.start_project_unit_of_work,
            lambda p: StartProject(p.project_plans, p.scorings, p.promotion, p.audit),
        )
        wire(deps.project_plan_unit_of_work, lambda p: ProjectPlanReader(p.project_plans))
        wire(deps.plan_unit_of_work, lambda p: PlanSettingsService(p.plan_settings, p.audit))
        wire(deps.unit_of_work, lambda p: p.promotion)
        wire(
            deps.list_deliverables_unit_of_work, lambda p: ListDeliverables(p.deliverables, p.roles)
        )
        wire(
            deps.create_deliverable_unit_of_work,
            lambda p: CreateDeliverable(p.deliverables, p.roles, p.audit),
        )
        wire(
            deps.edit_deliverable_unit_of_work,
            lambda p: EditDeliverable(p.deliverables, p.roles, p.audit),
        )
        wire(
            deps.transition_deliverable_unit_of_work,
            lambda p: TransitionDeliverable(p.deliverables, p.roles, p.audit),
        )
        wire(
            deps.list_change_requests_unit_of_work,
            lambda p: ListChangeRequests(p.change_requests, p.roles),
        )
        wire(
            deps.create_change_request_unit_of_work,
            lambda p: CreateChangeRequest(p.change_requests, p.directory, p.roles, p.audit),
        )
        wire(
            deps.edit_change_request_unit_of_work,
            lambda p: EditChangeRequest(p.change_requests, p.directory, p.roles, p.audit),
        )
        wire(
            deps.transition_change_request_unit_of_work,
            lambda p: TransitionChangeRequest(p.change_requests, p.roles, p.audit),
        )
        wire(deps.list_risks_unit_of_work, lambda p: ListRisks(p.risks, p.roles))
        wire(deps.create_risk_unit_of_work, lambda p: CreateRisk(p.risks, p.roles, p.audit))
        wire(
            deps.propose_risk_unit_of_work,
            lambda p: ProposeRiskFromAlert(p.risks, p.alerts, p.roles, p.audit),
        )
        wire(deps.edit_risk_unit_of_work, lambda p: EditRisk(p.risks, p.roles, p.audit))
        wire(deps.transition_risk_unit_of_work, lambda p: TransitionRisk(p.risks, p.roles, p.audit))
        wire(deps.list_tasks_unit_of_work, lambda p: ListTasks(p.tasks, p.roles, clock=p.clock))
        wire(
            deps.create_task_unit_of_work,
            lambda p: CreateTask(p.tasks, p.roles, p.audit, clock=p.clock),
        )
        wire(
            deps.edit_task_unit_of_work,
            lambda p: EditTask(p.tasks, p.roles, p.audit, clock=p.clock),
        )
        wire(
            deps.transition_task_unit_of_work,
            lambda p: TransitionTask(p.tasks, p.roles, p.audit, clock=p.clock),
        )
        wire(
            deps.commit_task_unit_of_work,
            lambda p: CommitTask(p.tasks, p.roles, p.audit, clock=p.clock),
        )
        wire(
            deps.withdraw_commitment_unit_of_work,
            lambda p: WithdrawCommitment(p.tasks, p.roles, p.audit, clock=p.clock),
        )
        wire(
            deps.record_miss_cause_unit_of_work,
            lambda p: RecordMissCause(p.tasks, p.roles, p.audit, clock=p.clock),
        )
        wire(
            deps.edit_wip_limit_unit_of_work,
            lambda p: EditWipLimit(p.tasks, p.roles, p.audit),
        )
        wire(deps.list_decisions_unit_of_work, lambda p: ListDecisions(p.decisions, p.roles))
        wire(
            deps.record_decision_unit_of_work,
            lambda p: RecordDecision(p.decisions, p.roles, p.audit),
        )
        wire(
            deps.municipal_procedure_unit_of_work,
            lambda p: GetMunicipalProcedure(p.municipal, p.roles, p.pauses),
        )
        for dependency, use_case in (
            (deps.present_procedure_unit_of_work, PresentProcedure),
            (deps.register_requirement_unit_of_work, RegisterRequirement),
            (deps.correct_requirement_unit_of_work, CorrectRequirement),
            (deps.grant_license_unit_of_work, GrantLicense),
        ):
            wire(
                dependency,
                lambda p, use_case=use_case: use_case(p.municipal, p.pauses, p.roles, p.audit),
            )
        self._wire_export(app)
        wire(
            deps.toggle_requirement_task_unit_of_work,
            lambda p: ToggleRequirementTask(p.municipal, p.roles, p.audit),
        )

    def _wire_export(self, app: Any) -> None:
        """The export opens its own units (a read, then the audit), each a fake transaction."""
        db = self.db

        def study_builder() -> Callable[[RequestContext], ExportStudy]:
            def build(context: RequestContext) -> ExportStudy:
                @contextmanager
                def open_reader() -> Iterator[Any]:
                    with db.transaction() as tx:
                        yield FakeStudySnapshot(tx, context.study_id)

                @contextmanager
                def open_audit() -> Iterator[Any]:
                    with db.transaction() as tx:
                        yield FakeAuditLog(tx, context.study_id)

                return ExportStudy(open_reader, open_audit)

            return build

        def sheet_builder() -> Callable[[RequestContext], ExportProjectSheet]:
            def build(context: RequestContext) -> ExportProjectSheet:
                @contextmanager
                def open_reader() -> Iterator[Any]:
                    with db.transaction() as tx:
                        yield FakeSheetReader(tx, context.study_id)

                @contextmanager
                def open_audit() -> Iterator[Any]:
                    with db.transaction() as tx:
                        yield FakeAuditLog(tx, context.study_id)

                return ExportProjectSheet(open_reader, FpdfSheetRenderer(), open_audit)

            return build

        app.dependency_overrides[deps.export_study_builder] = study_builder
        app.dependency_overrides[deps.export_project_sheet_builder] = sheet_builder


class Ports:
    """The study-scoped fakes of one unit of work. The audit log and the role reader are shared
    by every use case of the unit, as in the composition roots."""

    def __init__(
        self,
        tx: FakeDatabase,
        settings: Settings,
        context: RequestContext,
        clock: Callable[[], Any] | None = None,
    ) -> None:
        study = context.study_id
        self.clock = clock or utc_now
        self.audit = FakeAuditLog(tx, study)
        self.roles = roles_for(tx, settings, context)
        self.briefs = FakeBriefs(tx, study)
        self.packages = FakePreliminaryPackages(tx, study)
        self.technical_data = FakeTechnicalData(tx, study)
        self.scorings = FakeScorings(tx, study)
        self.scoring_settings = FakeScoringSettings(tx, study)
        self.project_plans = FakeProjectPlans(tx, study)
        self.plan_settings = FakePlanSettings(tx, study)
        self.deliverables = FakeDeliverables(tx, study)
        self.directory = FakeDeliverableDirectory(tx, study)
        self.change_requests = FakeChangeRequests(tx, study)
        self.risks = FakeRisks(tx, study)
        self.tasks = FakeTasks(tx, study)
        self.alerts = FakeTechnicalDataAlerts(tx, study)
        self.decisions = FakeDecisions(tx, study)
        self.municipal = FakeMunicipal(tx, study)
        self.pauses = FakePauses(tx, study)
        self.promotion = PromotionService(
            FakeLifecycle(tx, study), self.audit, VALIDATORS_BY_PHASE, self.roles
        )

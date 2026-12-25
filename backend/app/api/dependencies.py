"""FastAPI dependencies shared by the routes."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from functools import lru_cache
from typing import Annotated, TypeVar

import psycopg
from fastapi import Depends, Header, HTTPException

from backend.app.access.application.manage_project_members import ManageProjectMembers
from backend.app.access.domain.ports import ProjectRoleReader
from backend.app.access.infrastructure.dev_project_roles import DevProjectRoles
from backend.app.access.infrastructure.postgres_project_directory import PostgresProjectDirectory
from backend.app.access.infrastructure.postgres_project_members import PostgresProjectMembers
from backend.app.audit.infrastructure.postgres_audit_log import PostgresAuditLog
from backend.app.briefing.application.get_brief import GetBrief
from backend.app.briefing.application.promote_brief import PromoteBrief
from backend.app.briefing.application.update_brief import UpdateBrief
from backend.app.briefing.infrastructure.postgres_briefs import PostgresBriefs
from backend.app.changes.application.create_change_request import CreateChangeRequest
from backend.app.changes.application.edit_change_request import EditChangeRequest
from backend.app.changes.application.list_change_requests import ListChangeRequests
from backend.app.changes.application.transition_change_request import TransitionChangeRequest
from backend.app.changes.infrastructure.postgres_change_requests import (
    PostgresChangeRequests,
    PostgresDeliverableDirectory,
)
from backend.app.deliverables.application.create_deliverable import CreateDeliverable
from backend.app.deliverables.application.edit_deliverable import EditDeliverable
from backend.app.deliverables.application.list_deliverables import ListDeliverables
from backend.app.deliverables.application.transition_deliverable import TransitionDeliverable
from backend.app.deliverables.infrastructure.postgres_deliverables import PostgresDeliverables
from backend.app.export.application.export_project_sheet import ExportProjectSheet
from backend.app.export.application.export_study import ExportStudy
from backend.app.export.infrastructure.pdf_sheet import FpdfSheetRenderer
from backend.app.export.infrastructure.postgres_study_snapshot import PostgresStudySnapshot
from backend.app.external_data.application.get_cadastral_property import GetCadastralProperty
from backend.app.external_data.application.get_plot_geometry import GetPlotGeometry
from backend.app.external_data.application.get_plot_slope import GetPlotSlope
from backend.app.external_data.application.get_pv_yield import GetPvYield
from backend.app.external_data.application.get_relief import GetRelief
from backend.app.external_data.application.get_terrain_profile import GetTerrainProfile
from backend.app.external_data.domain.ports import (
    CadastreGateway,
    ElevationGateway,
    PlotGateway,
    PvGateway,
    ReliefGateway,
)
from backend.app.external_data.infrastructure.http_cadastre_gateway import HttpCadastreGateway
from backend.app.external_data.infrastructure.http_elevation_gateway import HttpElevationGateway
from backend.app.external_data.infrastructure.http_plot_gateway import HttpPlotGateway
from backend.app.external_data.infrastructure.http_pv_gateway import HttpPvGateway
from backend.app.external_data.infrastructure.http_relief_gateway import HttpReliefGateway
from backend.app.external_data.infrastructure.postgres_cadastre_cache import (
    PostgresCadastreCache,
)
from backend.app.external_data.infrastructure.postgres_plot_cache import PostgresPlotCache
from backend.app.external_data.infrastructure.postgres_pv_cache import PostgresPvCache
from backend.app.external_data.infrastructure.postgres_relief_cache import PostgresReliefCache
from backend.app.external_data.infrastructure.postgres_terrain_cache import PostgresTerrainCache
from backend.app.lifecycle.application.next_milestone_service import NextMilestoneService
from backend.app.lifecycle.application.promotion_service import PromotionService
from backend.app.lifecycle.application.validators import VALIDATORS_BY_PHASE
from backend.app.lifecycle.infrastructure.postgres_lifecycle import PostgresLifecycle
from backend.app.municipal.application.correct_requirement import CorrectRequirement
from backend.app.municipal.application.get_municipal_procedure import GetMunicipalProcedure
from backend.app.municipal.application.grant_license import GrantLicense
from backend.app.municipal.application.present_procedure import PresentProcedure
from backend.app.municipal.application.register_requirement import RegisterRequirement
from backend.app.municipal.application.toggle_requirement_task import ToggleRequirementTask
from backend.app.municipal.infrastructure.postgres_municipal import PostgresMunicipal
from backend.app.opportunity.application.create_opportunity import CreateOpportunity
from backend.app.opportunity.application.get_project_sheet import GetProjectSheet
from backend.app.opportunity.application.plan_settings import PlanSettingsService
from backend.app.opportunity.application.promote_project_sheet import PromoteProjectSheet
from backend.app.opportunity.application.scoring import ScoringService, ScoringSettingsService
from backend.app.opportunity.application.start_project import ProjectPlanReader, StartProject
from backend.app.opportunity.application.update_project_sheet import UpdateProjectSheet
from backend.app.opportunity.infrastructure.postgres_opportunity import PostgresOpportunities
from backend.app.opportunity.infrastructure.postgres_plan_settings import PostgresPlanSettings
from backend.app.opportunity.infrastructure.postgres_project_plans import PostgresProjectPlans
from backend.app.opportunity.infrastructure.postgres_project_sheets import PostgresProjectSheets
from backend.app.opportunity.infrastructure.postgres_scoring import (
    PostgresScorings,
    PostgresScoringSettings,
)
from backend.app.portfolio.application.queries import PortfolioQueries
from backend.app.portfolio.infrastructure.postgres_projects import PostgresProjects
from backend.app.preliminary.application.get_package import GetPackage
from backend.app.preliminary.application.promote_package import PromotePackage
from backend.app.preliminary.application.update_package import UpdatePackage
from backend.app.preliminary.infrastructure.postgres_preliminary_packages import (
    PostgresPreliminaryPackages,
)
from backend.app.risks.application.create_risk import CreateRisk
from backend.app.risks.application.edit_risk import EditRisk
from backend.app.risks.application.list_decisions import ListDecisions
from backend.app.risks.application.list_risks import ListRisks
from backend.app.risks.application.propose_risk_from_alert import ProposeRiskFromAlert
from backend.app.risks.application.record_decision import RecordDecision
from backend.app.risks.application.transition_risk import TransitionRisk
from backend.app.risks.infrastructure.postgres_decisions import PostgresDecisions
from backend.app.risks.infrastructure.postgres_risks import PostgresRisks
from backend.app.risks.infrastructure.technical_data_alerts import TechnicalDataAlerts
from backend.app.shared.config import Settings
from backend.app.shared.db import (
    enter_study,
    identity_transaction,
    study_snapshot_transaction,
    study_transaction,
)
from backend.app.study.application.authenticate import Authenticate, check_token
from backend.app.study.application.manage_members import ManageMembers
from backend.app.study.domain.context import Qualification, RequestContext, Role
from backend.app.study.domain.errors import (
    EmailNotVerified,
    MemberRevoked,
    MfaRequired,
    NotInvited,
    StudyError,
    Unauthenticated,
)
from backend.app.study.domain.ports import TokenClaims, TokenVerifier
from backend.app.study.infrastructure.postgres_members import (
    PostgresMemberResolver,
    PostgresMembers,
)
from backend.app.study.infrastructure.supabase_jwt_verifier import SupabaseJwtVerifier
from backend.app.tasks.application.commit_task import CommitTask
from backend.app.tasks.application.create_task import CreateTask
from backend.app.tasks.application.edit_task import EditTask
from backend.app.tasks.application.edit_wip_limit import EditWipLimit
from backend.app.tasks.application.list_tasks import ListTasks
from backend.app.tasks.application.record_miss_cause import RecordMissCause
from backend.app.tasks.application.transition_task import TransitionTask
from backend.app.tasks.application.withdraw_commitment import WithdrawCommitment
from backend.app.tasks.infrastructure.postgres_tasks import PostgresTasks
from backend.app.technical_data.application.edit_datum import EditDatum
from backend.app.technical_data.application.get_alerts import GetAlerts
from backend.app.technical_data.application.get_capacity import GetCapacity
from backend.app.technical_data.application.get_technical_data import GetTechnicalData
from backend.app.technical_data.application.refresh_technical_data import (
    RefreshSession,
    RefreshTechnicalData,
)
from backend.app.technical_data.application.restore_datum import RestoreDatum
from backend.app.technical_data.application.use_cases import TechnicalDataUseCases
from backend.app.technical_data.application.verify_all import VerifyAll
from backend.app.technical_data.application.verify_datum import VerifyDatum
from backend.app.technical_data.infrastructure.postgres_project_facts import (
    PostgresProjectFacts,
)
from backend.app.technical_data.infrastructure.postgres_technical_data import (
    PostgresTechnicalData,
)
from backend.app.technical_data.infrastructure.postgres_technical_projects import (
    PostgresTechnicalProjects,
)
from backend.app.timing.application.get_project_timing import GetProjectTiming
from backend.app.timing.application.overdue_notices import OverdueNotices
from backend.app.timing.application.pause_service import PauseService
from backend.app.timing.infrastructure.postgres_pauses import PostgresPauses
from backend.app.timing.infrastructure.postgres_project_timing import PostgresProjectTiming
from backend.app.to_promote.application.queue import ToPromoteQueue
from backend.app.to_promote.domain.ports import RoleDirectory
from backend.app.to_promote.infrastructure.dev_role_directory import DevRoleDirectory
from backend.app.to_promote.infrastructure.postgres_candidates import PostgresCandidates
from backend.app.to_promote.infrastructure.postgres_role_directory import PostgresRoleDirectory
from backend.app.weekly_report.application.gather_packet import GatherPacket
from backend.app.weekly_report.application.generate_weekly_report import (
    GenerateWeeklyReport,
    ReportStore,
)
from backend.app.weekly_report.application.read_weekly_reports import ReadWeeklyReports
from backend.app.weekly_report.domain.ports import DraftWriter
from backend.app.weekly_report.infrastructure.postgres_weekly_reports import (
    PostgresAiRuns,
    PostgresWeeklyReports,
)
from backend.app.weekly_report.infrastructure.unconfigured_draft_writer import (
    UnconfiguredDraftWriter,
)


@lru_cache
def get_settings() -> Settings:
    return Settings()


@lru_cache
def _supabase_verifier(supabase_url: str) -> SupabaseJwtVerifier:
    """One verifier per process, so the downloaded keys are cached across requests."""
    return SupabaseJwtVerifier(supabase_url)


def token_verifier(settings: Annotated[Settings, Depends(get_settings)]) -> TokenVerifier:
    return _supabase_verifier(settings.supabase_url)


AuthenticateUnitOfWork = Callable[[], AbstractContextManager[Authenticate]]


def authenticate_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
    verifier: Annotated[TokenVerifier, Depends(token_verifier)],
) -> AuthenticateUnitOfWork:
    """Composition root for sign-in: the member lookup, the activation and its audit event
    share one transaction."""

    @contextmanager
    def open_unit() -> Iterator[Authenticate]:
        with identity_transaction(settings.database_url) as conn:
            yield Authenticate(
                verifier,
                PostgresMemberResolver(conn),
                PostgresAuditLog(conn),
                mfa_required=settings.mfa_required,
            )

    return open_unit


_AUTH_STATUS = {
    Unauthenticated: 401,
    NotInvited: 403,
    MemberRevoked: 403,
    MfaRequired: 403,
    EmailNotVerified: 403,
}


def study_http_error(error: StudyError, default_status: int = 422) -> HTTPException:
    """The `{detail: {code, message}}` answer shared by every study-context rejection."""
    status = _AUTH_STATUS.get(type(error), default_status)
    headers = {"WWW-Authenticate": "Bearer"} if status == 401 else None
    return HTTPException(
        status, detail={"code": error.code, "message": error.message}, headers=headers
    )


def _bearer_token(authorization: str | None) -> str:
    scheme, _, token = (authorization or "").partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise study_http_error(Unauthenticated())
    return token.strip()


def _dev_context(settings: Settings) -> RequestContext:
    return RequestContext(
        study_id=settings.dev_study_id,
        user_id=settings.dev_user_id,
        role=Role(settings.dev_role),
        qualifications=frozenset(Qualification(h) for h in settings.dev_qualifications),
    )


def request_context(
    settings: Annotated[Settings, Depends(get_settings)],
    verifier: Annotated[TokenVerifier, Depends(token_verifier)],
    open_authenticate: Annotated[AuthenticateUnitOfWork, Depends(authenticate_unit_of_work)],
    authorization: Annotated[str | None, Header()] = None,
) -> RequestContext:
    """`AUTH_MODE=dev`: the fixed, fictitious development context. `AUTH_MODE=supabase`: the
    context of the invited member who owns the bearer token."""
    if settings.auth_mode == "dev":
        return _dev_context(settings)
    token = _bearer_token(authorization)
    try:
        # Signature and claims first: only a trustworthy token opens a database connection.
        claims = check_token(verifier, token)
        with open_authenticate() as authenticate:
            return authenticate.admit(claims)
    except StudyError as error:
        raise study_http_error(error) from error


def verified_claims(
    settings: Annotated[Settings, Depends(get_settings)],
    verifier: Annotated[TokenVerifier, Depends(token_verifier)],
    authorization: Annotated[str | None, Header()] = None,
) -> TokenClaims | None:
    """The bearer token's claims, checked without the database (`None` in `AUTH_MODE=dev`).
    Runs as a dependency, so a bad token is rejected before the route opens a connection."""
    if settings.auth_mode == "dev":
        return None
    try:
        return check_token(verifier, _bearer_token(authorization))
    except StudyError as error:
        raise study_http_error(error) from error


T = TypeVar("T")
AuthenticatedUnitOfWork = Callable[[], AbstractContextManager[tuple[RequestContext, T]]]


@contextmanager
def authenticated_unit(
    settings: Settings,
    verifier: TokenVerifier,
    claims: TokenClaims | None,
    build: Callable[[psycopg.Connection, RequestContext], T],
) -> Iterator[tuple[RequestContext, T]]:
    """One transaction for the whole request: who is calling, then the endpoint's work.

    The member is resolved on the transaction the work will use, which then runs as
    `rgb_app` with the member's study (`resolve` sets it). It commits when the route leaves
    the `with`, before the response is sent. Without claims (`AUTH_MODE=dev`) it is the
    fictitious context on its own study transaction, as before.
    """
    if claims is None:
        context = _dev_context(settings)
        with study_transaction(settings.database_url, context) as conn:
            yield context, build(conn, context)
        return
    with identity_transaction(settings.database_url) as conn:
        resolver = PostgresMemberResolver(conn)
        authenticate = Authenticate(
            verifier, resolver, PostgresAuditLog(conn), mfa_required=settings.mfa_required
        )
        try:
            context = authenticate.admit(claims)
        except StudyError as error:
            raise study_http_error(error) from error
        if resolver.activated:
            # First sign-in: keep the activation and its audit event even if the work fails,
            # as when they had a transaction of their own. Only once per member.
            conn.commit()
            enter_study(conn, context.study_id)
        yield context, build(conn, context)


MembersUnitOfWork = Callable[[RequestContext], AbstractContextManager[ManageMembers]]


def members_unit_of_work(settings: Annotated[Settings, Depends(get_settings)]) -> MembersUnitOfWork:
    """Composition root for the members: rows and audit in one transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[ManageMembers]:
        with study_transaction(settings.database_url, context) as conn:
            yield ManageMembers(PostgresMembers(conn), PostgresAuditLog(conn))

    return open_unit


def project_roles(conn, settings: Settings, context: RequestContext) -> ProjectRoleReader:
    """Who holds which function in a project: the real assignments, except in `dev` mode."""
    if settings.auth_mode == "dev":
        return DevProjectRoles(context)
    return PostgresProjectMembers(conn)


ProjectMembersUnitOfWork = Callable[[RequestContext], AbstractContextManager[ManageProjectMembers]]


def project_members_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> ProjectMembersUnitOfWork:
    """Composition root for the project team: assignments and audit in one transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[ManageProjectMembers]:
        with study_transaction(settings.database_url, context) as conn:
            yield ManageProjectMembers(
                PostgresProjectDirectory(conn),
                PostgresProjectMembers(conn),
                PostgresMembers(conn),
                PostgresAuditLog(conn),
            )

    return open_unit


NextMilestoneUnitOfWork = Callable[[RequestContext], AbstractContextManager[NextMilestoneService]]


def next_milestone_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> NextMilestoneUnitOfWork:
    """Composition root for the next milestone (RGB-11): columns and audit in one transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[NextMilestoneService]:
        with study_transaction(settings.database_url, context) as conn:
            yield NextMilestoneService(
                PostgresLifecycle(conn),
                PostgresAuditLog(conn),
                project_roles(conn, settings, context),
            )

    return open_unit


UnitOfWork = Callable[[RequestContext], AbstractContextManager[PromotionService]]


def unit_of_work(settings: Annotated[Settings, Depends(get_settings)]) -> UnitOfWork:
    """Composition root: one transaction per request with the study set."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[PromotionService]:
        with study_transaction(settings.database_url, context) as conn:
            yield PromotionService(
                PostgresLifecycle(conn),
                PostgresAuditLog(conn),
                VALIDATORS_BY_PHASE,
                project_roles(conn, settings, context),
            )

    return open_unit


OpportunityUnitOfWork = Callable[[RequestContext], AbstractContextManager[CreateOpportunity]]


def opportunity_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> OpportunityUnitOfWork:
    """Composition root for creating opportunities: project, opportunity and audit in one
    transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[CreateOpportunity]:
        with study_transaction(settings.database_url, context) as conn:
            yield CreateOpportunity(PostgresOpportunities(conn), PostgresAuditLog(conn))

    return open_unit


PortfolioUnitOfWork = Callable[[RequestContext], AbstractContextManager[PortfolioQueries]]


def portfolio_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> PortfolioUnitOfWork:
    """Composition root for the portfolio reads: one RLS-scoped transaction per request."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[PortfolioQueries]:
        with study_transaction(settings.database_url, context) as conn:
            yield PortfolioQueries(PostgresProjects(conn))

    return open_unit


def authenticated_portfolio_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
    verifier: Annotated[TokenVerifier, Depends(token_verifier)],
    claims: Annotated[TokenClaims | None, Depends(verified_claims)],
) -> AuthenticatedUnitOfWork[PortfolioQueries]:
    """Portfolio reads in the same transaction as the caller's authentication (RGB-55)."""

    def build(conn: psycopg.Connection, context: RequestContext) -> PortfolioQueries:
        return PortfolioQueries(PostgresProjects(conn))

    return lambda: authenticated_unit(settings, verifier, claims, build)


ToPromoteUnitOfWork = Callable[[RequestContext], AbstractContextManager[ToPromoteQueue]]


def to_promote_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> ToPromoteUnitOfWork:
    """Composition root of the "to promote" list: one RLS-scoped, read-only transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[ToPromoteQueue]:
        with study_transaction(settings.database_url, context) as conn:
            roles: RoleDirectory = (
                DevRoleDirectory() if settings.auth_mode == "dev" else PostgresRoleDirectory(conn)
            )
            yield ToPromoteQueue(PostgresCandidates(conn), roles)

    return open_unit


NoticesUnitOfWork = Callable[[RequestContext], AbstractContextManager[OverdueNotices]]


def notices_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> NoticesUnitOfWork:
    """Composition root of the notices (RGB-21): one RLS-scoped, read-only transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[OverdueNotices]:
        with study_transaction(settings.database_url, context) as conn:
            roles: RoleDirectory = (
                DevRoleDirectory() if settings.auth_mode == "dev" else PostgresRoleDirectory(conn)
            )
            yield OverdueNotices(PostgresPauses(conn), roles)

    return open_unit


PlanUnitOfWork = Callable[[RequestContext], AbstractContextManager[PlanSettingsService]]


def plan_unit_of_work(settings: Annotated[Settings, Depends(get_settings)]) -> PlanUnitOfWork:
    """Composition root for the plan settings: one transaction per request."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[PlanSettingsService]:
        with study_transaction(settings.database_url, context) as conn:
            yield PlanSettingsService(PostgresPlanSettings(conn), PostgresAuditLog(conn))

    return open_unit


PauseUnitOfWork = Callable[[RequestContext], AbstractContextManager[PauseService]]


def pause_unit_of_work(settings: Annotated[Settings, Depends(get_settings)]) -> PauseUnitOfWork:
    """Composition root for pausing and resuming: row, flag and audit in one transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[PauseService]:
        with study_transaction(settings.database_url, context) as conn:
            yield PauseService(
                PostgresPauses(conn),
                PostgresAuditLog(conn),
                project_roles(conn, settings, context),
            )

    return open_unit


TimingUnitOfWork = Callable[[RequestContext], AbstractContextManager[GetProjectTiming]]


def timing_unit_of_work(settings: Annotated[Settings, Depends(get_settings)]) -> TimingUnitOfWork:
    """Composition root for a project's timing: one RLS-scoped, read-only transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[GetProjectTiming]:
        with study_transaction(settings.database_url, context) as conn:
            yield GetProjectTiming(PostgresProjectTiming(conn))

    return open_unit


ScoringUnitOfWork = Callable[[RequestContext], AbstractContextManager[ScoringService]]


def scoring_unit_of_work(settings: Annotated[Settings, Depends(get_settings)]) -> ScoringUnitOfWork:
    """Composition root for scoring: the frozen row and its audit in one transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[ScoringService]:
        with study_transaction(settings.database_url, context) as conn:
            yield ScoringService(
                PostgresScorings(conn), PostgresScoringSettings(conn), PostgresAuditLog(conn)
            )

    return open_unit


ScoringSettingsUnitOfWork = Callable[
    [RequestContext], AbstractContextManager[ScoringSettingsService]
]


def scoring_settings_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> ScoringSettingsUnitOfWork:
    """Composition root for the scoring settings: one transaction per request."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[ScoringSettingsService]:
        with study_transaction(settings.database_url, context) as conn:
            yield ScoringSettingsService(PostgresScoringSettings(conn), PostgresAuditLog(conn))

    return open_unit


StartProjectUnitOfWork = Callable[[RequestContext], AbstractContextManager[StartProject]]


def start_project_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> StartProjectUnitOfWork:
    """Composition root for starting a project: plan, frozen content, promotion and audit in one
    transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[StartProject]:
        with study_transaction(settings.database_url, context) as conn:
            audit_log = PostgresAuditLog(conn)
            yield StartProject(
                PostgresProjectPlans(conn),
                PostgresScorings(conn),
                PromotionService(
                    PostgresLifecycle(conn),
                    audit_log,
                    VALIDATORS_BY_PHASE,
                    project_roles(conn, settings, context),
                ),
                audit_log,
            )

    return open_unit


ProjectPlanUnitOfWork = Callable[[RequestContext], AbstractContextManager[ProjectPlanReader]]


def project_plan_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> ProjectPlanUnitOfWork:
    """Composition root for reading the confirmed plan: one RLS-scoped transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[ProjectPlanReader]:
        with study_transaction(settings.database_url, context) as conn:
            yield ProjectPlanReader(PostgresProjectPlans(conn))

    return open_unit


ProjectSheetUnitOfWork = Callable[[RequestContext], AbstractContextManager[GetProjectSheet]]


def project_sheet_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> ProjectSheetUnitOfWork:
    """Composition root for reading the project sheet: one RLS-scoped transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[GetProjectSheet]:
        with study_transaction(settings.database_url, context) as conn:
            yield GetProjectSheet(PostgresProjectSheets(conn), PostgresProjectPlans(conn))

    return open_unit


UpdateProjectSheetUnitOfWork = Callable[
    [RequestContext], AbstractContextManager[UpdateProjectSheet]
]


def update_project_sheet_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> UpdateProjectSheetUnitOfWork:
    """Composition root for editing the sheet: content and audit in one transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[UpdateProjectSheet]:
        with study_transaction(settings.database_url, context) as conn:
            yield UpdateProjectSheet(
                PostgresProjectSheets(conn), PostgresProjectPlans(conn), PostgresAuditLog(conn)
            )

    return open_unit


PromoteProjectSheetUnitOfWork = Callable[
    [RequestContext], AbstractContextManager[PromoteProjectSheet]
]


def promote_project_sheet_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> PromoteProjectSheetUnitOfWork:
    """Composition root for promoting from phase 1: finalized content, frozen version, phase
    change, next deliverable and audit in one transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[PromoteProjectSheet]:
        with study_transaction(settings.database_url, context) as conn:
            audit_log = PostgresAuditLog(conn)
            yield PromoteProjectSheet(
                PostgresProjectSheets(conn),
                PostgresProjectPlans(conn),
                PromotionService(
                    PostgresLifecycle(conn),
                    audit_log,
                    VALIDATORS_BY_PHASE,
                    project_roles(conn, settings, context),
                ),
                audit_log,
            )

    return open_unit


BriefUnitOfWork = Callable[[RequestContext], AbstractContextManager[GetBrief]]


def brief_unit_of_work(settings: Annotated[Settings, Depends(get_settings)]) -> BriefUnitOfWork:
    """Composition root for reading the brief: one RLS-scoped transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[GetBrief]:
        with study_transaction(settings.database_url, context) as conn:
            yield GetBrief(
                PostgresBriefs(conn),
                PostgresTechnicalData(conn),
                project_roles(conn, settings, context),
            )

    return open_unit


UpdateBriefUnitOfWork = Callable[[RequestContext], AbstractContextManager[UpdateBrief]]


def update_brief_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> UpdateBriefUnitOfWork:
    """Composition root for editing the brief: draft and audit in one transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[UpdateBrief]:
        with study_transaction(settings.database_url, context) as conn:
            yield UpdateBrief(
                PostgresBriefs(conn),
                PostgresTechnicalData(conn),
                project_roles(conn, settings, context),
                PostgresAuditLog(conn),
            )

    return open_unit


PromoteBriefUnitOfWork = Callable[[RequestContext], AbstractContextManager[PromoteBrief]]


def promote_brief_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> PromoteBriefUnitOfWork:
    """Composition root for promoting from phase 2: finalized content, frozen version, phase
    change, next deliverable and audit in one transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[PromoteBrief]:
        with study_transaction(settings.database_url, context) as conn:
            audit_log = PostgresAuditLog(conn)
            roles = project_roles(conn, settings, context)
            yield PromoteBrief(
                PostgresBriefs(conn),
                PostgresTechnicalData(conn),
                roles,
                PromotionService(PostgresLifecycle(conn), audit_log, VALIDATORS_BY_PHASE, roles),
                audit_log,
            )

    return open_unit


PreliminaryPackageUnitOfWork = Callable[[RequestContext], AbstractContextManager[GetPackage]]


def preliminary_package_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> PreliminaryPackageUnitOfWork:
    """Composition root for reading the preliminary package: one RLS-scoped transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[GetPackage]:
        with study_transaction(settings.database_url, context) as conn:
            yield GetPackage(
                PostgresPreliminaryPackages(conn), project_roles(conn, settings, context)
            )

    return open_unit


UpdatePreliminaryPackageUnitOfWork = Callable[
    [RequestContext], AbstractContextManager[UpdatePackage]
]


def update_preliminary_package_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> UpdatePreliminaryPackageUnitOfWork:
    """Composition root for saving the preliminary package: draft and audit in one
    transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[UpdatePackage]:
        with study_transaction(settings.database_url, context) as conn:
            yield UpdatePackage(
                PostgresPreliminaryPackages(conn),
                project_roles(conn, settings, context),
                PostgresAuditLog(conn),
            )

    return open_unit


PromotePreliminaryPackageUnitOfWork = Callable[
    [RequestContext], AbstractContextManager[PromotePackage]
]


def promote_preliminary_package_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> PromotePreliminaryPackageUnitOfWork:
    """Composition root for promoting from phase 3: finalized content, frozen version, phase
    change, next deliverable and audit in one transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[PromotePackage]:
        with study_transaction(settings.database_url, context) as conn:
            audit_log = PostgresAuditLog(conn)
            roles = project_roles(conn, settings, context)
            yield PromotePackage(
                PostgresPreliminaryPackages(conn),
                roles,
                PromotionService(PostgresLifecycle(conn), audit_log, VALIDATORS_BY_PHASE, roles),
                audit_log,
            )

    return open_unit


ListDeliverablesUnitOfWork = Callable[[RequestContext], AbstractContextManager[ListDeliverables]]


def list_deliverables_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> ListDeliverablesUnitOfWork:
    """Composition root for listing the deliverables: one RLS-scoped transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[ListDeliverables]:
        with study_transaction(settings.database_url, context) as conn:
            yield ListDeliverables(
                PostgresDeliverables(conn), project_roles(conn, settings, context)
            )

    return open_unit


CreateDeliverableUnitOfWork = Callable[[RequestContext], AbstractContextManager[CreateDeliverable]]


def create_deliverable_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> CreateDeliverableUnitOfWork:
    """Composition root for creating a deliverable: row and audit in one transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[CreateDeliverable]:
        with study_transaction(settings.database_url, context) as conn:
            yield CreateDeliverable(
                PostgresDeliverables(conn),
                project_roles(conn, settings, context),
                PostgresAuditLog(conn),
            )

    return open_unit


EditDeliverableUnitOfWork = Callable[[RequestContext], AbstractContextManager[EditDeliverable]]


def edit_deliverable_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> EditDeliverableUnitOfWork:
    """Composition root for editing a deliverable: row and audit in one transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[EditDeliverable]:
        with study_transaction(settings.database_url, context) as conn:
            yield EditDeliverable(
                PostgresDeliverables(conn),
                project_roles(conn, settings, context),
                PostgresAuditLog(conn),
            )

    return open_unit


TransitionDeliverableUnitOfWork = Callable[
    [RequestContext], AbstractContextManager[TransitionDeliverable]
]


def transition_deliverable_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> TransitionDeliverableUnitOfWork:
    """Composition root for a documentary transition: row, immutable version and audit in one
    transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[TransitionDeliverable]:
        with study_transaction(settings.database_url, context) as conn:
            yield TransitionDeliverable(
                PostgresDeliverables(conn),
                project_roles(conn, settings, context),
                PostgresAuditLog(conn),
            )

    return open_unit


ListChangeRequestsUnitOfWork = Callable[
    [RequestContext], AbstractContextManager[ListChangeRequests]
]


def list_change_requests_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> ListChangeRequestsUnitOfWork:
    """Composition root for listing the change log: one RLS-scoped transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[ListChangeRequests]:
        with study_transaction(settings.database_url, context) as conn:
            yield ListChangeRequests(
                PostgresChangeRequests(conn), project_roles(conn, settings, context)
            )

    return open_unit


CreateChangeRequestUnitOfWork = Callable[
    [RequestContext], AbstractContextManager[CreateChangeRequest]
]


def create_change_request_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> CreateChangeRequestUnitOfWork:
    """Composition root for proposing a change: row and audit in one transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[CreateChangeRequest]:
        with study_transaction(settings.database_url, context) as conn:
            yield CreateChangeRequest(
                PostgresChangeRequests(conn),
                PostgresDeliverableDirectory(conn),
                project_roles(conn, settings, context),
                PostgresAuditLog(conn),
            )

    return open_unit


EditChangeRequestUnitOfWork = Callable[[RequestContext], AbstractContextManager[EditChangeRequest]]


def edit_change_request_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> EditChangeRequestUnitOfWork:
    """Composition root for editing a change: row and audit in one transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[EditChangeRequest]:
        with study_transaction(settings.database_url, context) as conn:
            yield EditChangeRequest(
                PostgresChangeRequests(conn),
                PostgresDeliverableDirectory(conn),
                project_roles(conn, settings, context),
                PostgresAuditLog(conn),
            )

    return open_unit


TransitionChangeRequestUnitOfWork = Callable[
    [RequestContext], AbstractContextManager[TransitionChangeRequest]
]


def transition_change_request_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> TransitionChangeRequestUnitOfWork:
    """Composition root for a change transition: row and audit in one transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[TransitionChangeRequest]:
        with study_transaction(settings.database_url, context) as conn:
            yield TransitionChangeRequest(
                PostgresChangeRequests(conn),
                project_roles(conn, settings, context),
                PostgresAuditLog(conn),
            )

    return open_unit


@lru_cache
def _http_cadastre_gateway() -> HttpCadastreGateway:
    """One HTTP client per process, so connections to the Catastro are reused."""
    return HttpCadastreGateway()


def cadastre_gateway() -> CadastreGateway:
    return _http_cadastre_gateway()


CadastreUnitOfWork = Callable[[RequestContext], AbstractContextManager[GetCadastralProperty]]


def cadastre_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
    gateway: Annotated[CadastreGateway, Depends(cadastre_gateway)],
) -> CadastreUnitOfWork:
    """Composition root for the cadastre lookup. No connection is taken here: the use case
    opens one short transaction to read the study's cache and, only on a miss, another to store
    the answer, so the (slow) Catastro call runs with the pool untouched."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[GetCadastralProperty]:
        @contextmanager
        def open_cache() -> Iterator[PostgresCadastreCache]:
            with study_transaction(settings.database_url, context) as conn:
                yield PostgresCadastreCache(conn)

        yield GetCadastralProperty(gateway, open_cache)

    return open_unit


@lru_cache
def _http_plot_gateway() -> HttpPlotGateway:
    """One HTTP client per process, so connections to the INSPIRE WFS are reused."""
    return HttpPlotGateway()


def plot_gateway() -> PlotGateway:
    return _http_plot_gateway()


PlotUnitOfWork = Callable[[RequestContext], AbstractContextManager[GetPlotGeometry]]


def plot_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
    gateway: Annotated[PlotGateway, Depends(plot_gateway)],
) -> PlotUnitOfWork:
    """Composition root for the plot lookup. As for the cadastre lookup, no connection is taken
    here: each cache access is its own short transaction, so the (slow) WFS call runs with the
    pool untouched."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[GetPlotGeometry]:
        @contextmanager
        def open_cache() -> Iterator[PostgresPlotCache]:
            with study_transaction(settings.database_url, context) as conn:
                yield PostgresPlotCache(conn)

        yield GetPlotGeometry(gateway, open_cache)

    return open_unit


@lru_cache
def _http_elevation_gateway() -> HttpElevationGateway:
    """One HTTP client per process, so connections to Open-Meteo are reused."""
    return HttpElevationGateway()


def elevation_gateway() -> ElevationGateway:
    return _http_elevation_gateway()


@lru_cache
def _http_pv_gateway() -> HttpPvGateway:
    """One HTTP client per process, so connections to PVGIS are reused."""
    return HttpPvGateway()


def pv_gateway() -> PvGateway:
    return _http_pv_gateway()


TerrainUnitOfWork = Callable[[RequestContext], AbstractContextManager[GetTerrainProfile]]


def terrain_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
    open_plot: Annotated[PlotUnitOfWork, Depends(plot_unit_of_work)],
    gateway: Annotated[ElevationGateway, Depends(elevation_gateway)],
) -> TerrainUnitOfWork:
    """Composition root for the terrain lookup. As for the plot, no connection is taken here:
    each cache access is its own short transaction, so the (slow) services run with the pool
    untouched."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[GetTerrainProfile]:
        @contextmanager
        def open_cache() -> Iterator[PostgresTerrainCache]:
            with study_transaction(settings.database_url, context) as conn:
                yield PostgresTerrainCache(conn)

        with open_plot(context) as get_plot:
            yield GetTerrainProfile(get_plot, gateway, open_cache)

    return open_unit


@lru_cache
def _http_relief_gateway() -> HttpReliefGateway:
    """One HTTP client per process, so connections to the IDEE are reused."""
    return HttpReliefGateway()


def relief_gateway() -> ReliefGateway:
    return _http_relief_gateway()


ReliefUnitOfWork = Callable[[RequestContext], AbstractContextManager[GetRelief]]


def relief_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
    open_plot: Annotated[PlotUnitOfWork, Depends(plot_unit_of_work)],
    gateway: Annotated[ReliefGateway, Depends(relief_gateway)],
) -> ReliefUnitOfWork:
    """Composition root for the relief lookup. As for the terrain, no connection is taken here:
    each cache access is its own short transaction, so the (slow) services run with the pool
    untouched."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[GetRelief]:
        @contextmanager
        def open_cache() -> Iterator[PostgresReliefCache]:
            with study_transaction(settings.database_url, context) as conn:
                yield PostgresReliefCache(conn)

        with open_plot(context) as get_plot:
            yield GetRelief(get_plot, gateway, open_cache)

    return open_unit


SlopeUnitOfWork = Callable[[RequestContext], AbstractContextManager[GetPlotSlope]]


def slope_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
    open_relief: Annotated[ReliefUnitOfWork, Depends(relief_unit_of_work)],
) -> SlopeUnitOfWork:
    """Composition root for the plot slope: the mean of the IGN relief, with the same cache
    and window defaults as the viewer. No connection is held while a service answers."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[GetPlotSlope]:
        with open_relief(context) as get_relief:
            yield GetPlotSlope(get_relief)

    return open_unit


PvUnitOfWork = Callable[[RequestContext], AbstractContextManager[GetPvYield]]


def pv_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
    open_plot: Annotated[PlotUnitOfWork, Depends(plot_unit_of_work)],
    gateway: Annotated[PvGateway, Depends(pv_gateway)],
) -> PvUnitOfWork:
    """Composition root for the photovoltaic yield: short cache transactions, none open while
    a service answers."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[GetPvYield]:
        @contextmanager
        def open_cache() -> Iterator[PostgresPvCache]:
            with study_transaction(settings.database_url, context) as conn:
                yield PostgresPvCache(conn)

        with open_plot(context) as get_plot:
            yield GetPvYield(get_plot, gateway, open_cache)

    return open_unit


TechnicalDataUnitOfWork = Callable[[RequestContext], AbstractContextManager[TechnicalDataUseCases]]


def technical_data_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> TechnicalDataUnitOfWork:
    """Composition root for reading and changing technical data: rows and audit in one
    transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[TechnicalDataUseCases]:
        with study_transaction(settings.database_url, context) as conn:
            projects = PostgresTechnicalProjects(conn)
            data = PostgresTechnicalData(conn)
            roles = project_roles(conn, settings, context)
            audit_log = PostgresAuditLog(conn)
            yield TechnicalDataUseCases(
                get=GetTechnicalData(projects, data),
                capacity=GetCapacity(projects, data),
                alerts=GetAlerts(projects, data, PostgresProjectFacts(conn)),
                edit=EditDatum(projects, data, roles, audit_log),
                restore=RestoreDatum(projects, data, roles, audit_log),
                verify=VerifyDatum(projects, data, roles, audit_log),
                verify_all=VerifyAll(projects, data, roles, audit_log),
            )

    return open_unit


RefreshTechnicalDataUnitOfWork = Callable[
    [RequestContext], AbstractContextManager[RefreshTechnicalData]
]


def refresh_technical_data_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
    open_cadastre: Annotated[CadastreUnitOfWork, Depends(cadastre_unit_of_work)],
    open_plot: Annotated[PlotUnitOfWork, Depends(plot_unit_of_work)],
    open_terrain: Annotated[TerrainUnitOfWork, Depends(terrain_unit_of_work)],
    open_relief: Annotated[ReliefUnitOfWork, Depends(relief_unit_of_work)],
    open_pv: Annotated[PvUnitOfWork, Depends(pv_unit_of_work)],
) -> RefreshTechnicalDataUnitOfWork:
    """Composition root for 'query again'. No connection is taken here: the use case opens a
    short transaction to check authority, calls the Catastro, INSPIRE, Open-Meteo, the IGN
    relief and PVGIS with none open (each cache access is its own short transaction), and opens
    another to write the data and their audit."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[RefreshTechnicalData]:
        @contextmanager
        def open_session() -> Iterator[RefreshSession]:
            with study_transaction(settings.database_url, context) as conn:
                yield RefreshSession(
                    PostgresTechnicalProjects(conn),
                    PostgresTechnicalData(conn),
                    project_roles(conn, settings, context),
                    PostgresAuditLog(conn),
                )

        with (
            open_cadastre(context) as get_property,
            open_plot(context) as get_plot,
            open_terrain(context) as get_terrain,
            open_relief(context) as get_relief,
            open_pv(context) as get_pv,
        ):
            yield RefreshTechnicalData(
                get_property,
                open_session,
                get_plot=get_plot,
                get_terrain=get_terrain,
                get_slope=GetPlotSlope(get_relief),
                get_pv=get_pv,
            )

    return open_unit


ListRisksUnitOfWork = Callable[[RequestContext], AbstractContextManager[ListRisks]]


def list_risks_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> ListRisksUnitOfWork:
    """Composition root for reading the risk register: one RLS-scoped transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[ListRisks]:
        with study_transaction(settings.database_url, context) as conn:
            yield ListRisks(PostgresRisks(conn), project_roles(conn, settings, context))

    return open_unit


CreateRiskUnitOfWork = Callable[[RequestContext], AbstractContextManager[CreateRisk]]


def create_risk_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> CreateRiskUnitOfWork:
    """Composition root for recording a risk or an issue: row and audit in one transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[CreateRisk]:
        with study_transaction(settings.database_url, context) as conn:
            yield CreateRisk(
                PostgresRisks(conn), project_roles(conn, settings, context), PostgresAuditLog(conn)
            )

    return open_unit


ProposeRiskUnitOfWork = Callable[[RequestContext], AbstractContextManager[ProposeRiskFromAlert]]


def propose_risk_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> ProposeRiskUnitOfWork:
    """Composition root for proposing a risk from an alert: the alerts are recalculated, and
    the row and its audit written, in one transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[ProposeRiskFromAlert]:
        with study_transaction(settings.database_url, context) as conn:
            yield ProposeRiskFromAlert(
                PostgresRisks(conn),
                TechnicalDataAlerts(conn),
                project_roles(conn, settings, context),
                PostgresAuditLog(conn),
            )

    return open_unit


EditRiskUnitOfWork = Callable[[RequestContext], AbstractContextManager[EditRisk]]


def edit_risk_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> EditRiskUnitOfWork:
    """Composition root for editing a risk or an issue: row and audit in one transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[EditRisk]:
        with study_transaction(settings.database_url, context) as conn:
            yield EditRisk(
                PostgresRisks(conn), project_roles(conn, settings, context), PostgresAuditLog(conn)
            )

    return open_unit


TransitionRiskUnitOfWork = Callable[[RequestContext], AbstractContextManager[TransitionRisk]]


def transition_risk_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> TransitionRiskUnitOfWork:
    """Composition root for a risk transition: the row, the issue it may open and the audit in
    one transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[TransitionRisk]:
        with study_transaction(settings.database_url, context) as conn:
            yield TransitionRisk(
                PostgresRisks(conn), project_roles(conn, settings, context), PostgresAuditLog(conn)
            )

    return open_unit


ListDecisionsUnitOfWork = Callable[[RequestContext], AbstractContextManager[ListDecisions]]


def list_decisions_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> ListDecisionsUnitOfWork:
    """Composition root for reading the decision register: one RLS-scoped transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[ListDecisions]:
        with study_transaction(settings.database_url, context) as conn:
            yield ListDecisions(PostgresDecisions(conn), project_roles(conn, settings, context))

    return open_unit


RecordDecisionUnitOfWork = Callable[[RequestContext], AbstractContextManager[RecordDecision]]


def record_decision_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> RecordDecisionUnitOfWork:
    """Composition root for recording a decision: row and audit in one transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[RecordDecision]:
        with study_transaction(settings.database_url, context) as conn:
            yield RecordDecision(
                PostgresDecisions(conn),
                project_roles(conn, settings, context),
                PostgresAuditLog(conn),
            )

    return open_unit


MunicipalProcedureUnitOfWork = Callable[
    [RequestContext], AbstractContextManager[GetMunicipalProcedure]
]


def municipal_procedure_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> MunicipalProcedureUnitOfWork:
    """Composition root for reading the municipal procedure: one RLS-scoped transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[GetMunicipalProcedure]:
        with study_transaction(settings.database_url, context) as conn:
            yield GetMunicipalProcedure(
                PostgresMunicipal(conn),
                project_roles(conn, settings, context),
                PostgresPauses(conn),
            )

    return open_unit


def _municipal_writer(
    settings: Settings, build: Callable[..., T]
) -> Callable[[RequestContext], AbstractContextManager[T]]:
    """The procedure, its requirement, the correction deliverable, the authority wait pause and
    the audit of a municipal write go in one transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[T]:
        with study_transaction(settings.database_url, context) as conn:
            yield build(
                repository=PostgresMunicipal(conn),
                pauses=PostgresPauses(conn),
                roles=project_roles(conn, settings, context),
                audit_log=PostgresAuditLog(conn),
            )

    return open_unit


PresentProcedureUnitOfWork = Callable[[RequestContext], AbstractContextManager[PresentProcedure]]
RegisterRequirementUnitOfWork = Callable[
    [RequestContext], AbstractContextManager[RegisterRequirement]
]
ToggleRequirementTaskUnitOfWork = Callable[
    [RequestContext], AbstractContextManager[ToggleRequirementTask]
]
CorrectRequirementUnitOfWork = Callable[
    [RequestContext], AbstractContextManager[CorrectRequirement]
]
GrantLicenseUnitOfWork = Callable[[RequestContext], AbstractContextManager[GrantLicense]]


def present_procedure_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> PresentProcedureUnitOfWork:
    """Composition root for presenting the municipal procedure (opens the authority wait)."""
    return _municipal_writer(settings, PresentProcedure)


def register_requirement_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> RegisterRequirementUnitOfWork:
    """Composition root for a municipal requirement (closes the authority wait)."""
    return _municipal_writer(settings, RegisterRequirement)


def toggle_requirement_task_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> ToggleRequirementTaskUnitOfWork:
    """Composition root for marking a task of the open requirement (no pause involved)."""

    def build(*, repository, pauses, roles, audit_log) -> ToggleRequirementTask:
        return ToggleRequirementTask(repository, roles, audit_log)

    return _municipal_writer(settings, build)


def correct_requirement_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> CorrectRequirementUnitOfWork:
    """Composition root for presenting a correction (reopens the authority wait)."""
    return _municipal_writer(settings, CorrectRequirement)


def grant_license_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> GrantLicenseUnitOfWork:
    """Composition root for the granted license (closes the authority wait)."""
    return _municipal_writer(settings, GrantLicense)


ListTasksUnitOfWork = Callable[[RequestContext], AbstractContextManager[ListTasks]]


def list_tasks_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> ListTasksUnitOfWork:
    """Composition root for reading a phase board: one RLS-scoped transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[ListTasks]:
        with study_transaction(settings.database_url, context) as conn:
            yield ListTasks(PostgresTasks(conn), project_roles(conn, settings, context))

    return open_unit


def _task_writer(
    settings: Settings, build: Callable[..., T]
) -> Callable[[RequestContext], AbstractContextManager[T]]:
    """A task, commitment or WIP limit change and its audit in one transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[T]:
        with study_transaction(settings.database_url, context) as conn:
            yield build(
                repository=PostgresTasks(conn),
                roles=project_roles(conn, settings, context),
                audit_log=PostgresAuditLog(conn),
            )

    return open_unit


CreateTaskUnitOfWork = Callable[[RequestContext], AbstractContextManager[CreateTask]]
EditTaskUnitOfWork = Callable[[RequestContext], AbstractContextManager[EditTask]]
TransitionTaskUnitOfWork = Callable[[RequestContext], AbstractContextManager[TransitionTask]]
CommitTaskUnitOfWork = Callable[[RequestContext], AbstractContextManager[CommitTask]]
WithdrawCommitmentUnitOfWork = Callable[
    [RequestContext], AbstractContextManager[WithdrawCommitment]
]
RecordMissCauseUnitOfWork = Callable[[RequestContext], AbstractContextManager[RecordMissCause]]
EditWipLimitUnitOfWork = Callable[[RequestContext], AbstractContextManager[EditWipLimit]]


def create_task_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> CreateTaskUnitOfWork:
    """Composition root for creating a task in the project's current phase."""
    return _task_writer(settings, CreateTask)


def edit_task_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> EditTaskUnitOfWork:
    """Composition root for editing a task's title or assignee."""
    return _task_writer(settings, EditTask)


def transition_task_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> TransitionTaskUnitOfWork:
    """Composition root for a task transition."""
    return _task_writer(settings, TransitionTask)


def commit_task_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> CommitTaskUnitOfWork:
    """Composition root for committing a task for a week (idempotent PUT)."""
    return _task_writer(settings, CommitTask)


def withdraw_commitment_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> WithdrawCommitmentUnitOfWork:
    """Composition root for withdrawing a commitment before Friday."""
    return _task_writer(settings, WithdrawCommitment)


def record_miss_cause_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> RecordMissCauseUnitOfWork:
    """Composition root for recording why a commitment was missed."""
    return _task_writer(settings, RecordMissCause)


def edit_wip_limit_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> EditWipLimitUnitOfWork:
    """Composition root for changing the project's WIP limit."""
    return _task_writer(settings, EditWipLimit)


ExportStudyBuilder = Callable[[RequestContext], ExportStudy]
ExportProjectSheetBuilder = Callable[[RequestContext], ExportProjectSheet]


@contextmanager
def _audit_unit(settings: Settings, context: RequestContext) -> Iterator[PostgresAuditLog]:
    """The export audits in a transaction of its own, after (or instead of) reading."""
    with study_transaction(settings.database_url, context) as conn:
        yield PostgresAuditLog(conn)


def export_study_builder(
    settings: Annotated[Settings, Depends(get_settings)],
) -> ExportStudyBuilder:
    """Composition root for the study export (RGB-44): one read-only snapshot under RLS, then
    the audit in its own transaction."""

    def build(context: RequestContext) -> ExportStudy:
        @contextmanager
        def open_reader() -> Iterator[PostgresStudySnapshot]:
            with study_snapshot_transaction(settings.database_url, context) as conn:
                yield PostgresStudySnapshot(conn, context.study_id)

        return ExportStudy(open_reader, lambda: _audit_unit(settings, context))

    return build


def export_project_sheet_builder(
    settings: Annotated[Settings, Depends(get_settings)],
) -> ExportProjectSheetBuilder:
    """Composition root for the project sheet PDF (RGB-44): the sheet as the screen reads it,
    then the audit in its own transaction."""

    def build(context: RequestContext) -> ExportProjectSheet:
        @contextmanager
        def open_reader() -> Iterator[GetProjectSheet]:
            with study_transaction(settings.database_url, context) as conn:
                yield GetProjectSheet(PostgresProjectSheets(conn), PostgresProjectPlans(conn))

        return ExportProjectSheet(
            open_reader, FpdfSheetRenderer(), lambda: _audit_unit(settings, context)
        )

    return build


GenerateWeeklyReportBuilder = Callable[[RequestContext], GenerateWeeklyReport]
WeeklyReportsUnitOfWork = Callable[[RequestContext], AbstractContextManager[ReadWeeklyReports]]


def draft_writer(settings: Annotated[Settings, Depends(get_settings)]) -> DraftWriter:
    """Claude when there is a key; otherwise a writer that says it is not configured."""
    key = settings.anthropic_api_key.get_secret_value().strip()
    if not key:
        return UnconfiguredDraftWriter(settings.weekly_report_model)
    # Imported on first use: the SDK takes over a second to load, and only this needs it.
    from backend.app.weekly_report.infrastructure.claude_draft_writer import ClaudeDraftWriter

    return ClaudeDraftWriter(key, settings.weekly_report_model)


def generate_weekly_report_builder(
    settings: Annotated[Settings, Depends(get_settings)],
    writer: Annotated[DraftWriter, Depends(draft_writer)],
) -> GenerateWeeklyReportBuilder:
    """Composition root for the weekly report (RGB-42): the data are read in a read-only
    snapshot, so generating cannot write to a project, and each record is a short transaction
    of its own, with none open while the model answers."""

    def build(context: RequestContext) -> GenerateWeeklyReport:
        @contextmanager
        def open_gather() -> Iterator[GatherPacket]:
            with study_snapshot_transaction(settings.database_url, context) as conn:
                yield GatherPacket(
                    PortfolioQueries(PostgresProjects(conn)),
                    GetProjectTiming(PostgresProjectTiming(conn)),
                    PostgresCandidates(conn),
                    PostgresRisks(conn),
                    PostgresTasks(conn),
                )

        @contextmanager
        def open_store() -> Iterator[ReportStore]:
            with study_transaction(settings.database_url, context) as conn:
                yield ReportStore(
                    PostgresWeeklyReports(conn), PostgresAiRuns(conn), PostgresAuditLog(conn)
                )

        return GenerateWeeklyReport(open_gather, open_store, writer)

    return build


def weekly_reports_unit_of_work(
    settings: Annotated[Settings, Depends(get_settings)],
) -> WeeklyReportsUnitOfWork:
    """Composition root for reading the weekly reports: one RLS-scoped transaction."""

    @contextmanager
    def open_unit(context: RequestContext) -> Iterator[ReadWeeklyReports]:
        with study_transaction(settings.database_url, context) as conn:
            yield ReadWeeklyReports(PostgresWeeklyReports(conn))

    return open_unit

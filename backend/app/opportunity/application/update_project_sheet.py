"""Edit the project sheet (RGB-17b): fields and recalculated plan of the phase 1 content.

Never changes the phase of the project and never touches the baseline plan.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from typing import Any

from backend.app.access.application.actors import decide
from backend.app.access.domain.actions import Action as Permission
from backend.app.audit.application.record import audit
from backend.app.audit.domain.event import Outcome
from backend.app.audit.domain.ports import AuditLog
from backend.app.lifecycle.domain.errors import NoAuthority
from backend.app.opportunity.domain.errors import (
    InvalidProjectType,
    InvalidScale,
    InvalidSheetRequest,
    InvalidWeeks,
    ProjectNotFound,
    SheetFieldError,
    SheetNotEditable,
)
from backend.app.opportunity.domain.ports import ProjectPlans, ProjectSheets
from backend.app.opportunity.domain.project_plan import ConfirmedPlan, ProposedPlan
from backend.app.opportunity.domain.project_sheet import (
    PLAN_KEY,
    ProjectSheet,
    SheetPermissions,
    SheetProject,
    build_sheet,
    plan_content,
    validate_sheet_update,
)
from backend.app.study.domain.context import RequestContext
from backend.app.timing.domain.traffic_light import clock_day

EDITABLE_PHASE = 1
_INPUT_ERRORS = (
    SheetFieldError,
    InvalidSheetRequest,
    InvalidProjectType,
    InvalidScale,
    InvalidWeeks,
)


@dataclass(frozen=True)
class UpdateSheetResult:
    sheet: ProjectSheet | None
    error: Exception | None


def _baseline_content(baseline: ConfirmedPlan | None) -> dict[str, Any] | None:
    if baseline is None:
        return None
    return plan_content(ProposedPlan(baseline.project_type, baseline.scale, baseline.weeks))


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class UpdateProjectSheet:
    def __init__(
        self,
        sheets: ProjectSheets,
        plans: ProjectPlans,
        audit_log: AuditLog,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._sheets = sheets
        self._plans = plans
        self._audit_log = audit_log
        self._clock = clock

    def execute(
        self, context: RequestContext, code: str, fields: Any, plan: Any
    ) -> UpdateSheetResult:
        """Business rejections are returned (and audited); only an unknown project is raised.

        Order of checks: project, phase 1, authority, validation.
        """
        project = self._sheets.get_project(code, lock=True)
        if project is None:
            raise ProjectNotFound(code)
        if project.current_phase != EDITABLE_PHASE:
            return self._reject(context, project, SheetNotEditable())
        decision = decide(context, Permission.EDIT_DELIVERABLE, project.id, EDITABLE_PHASE)
        if not decision.allowed:
            return self._reject(context, project, NoAuthority(EDITABLE_PHASE, list(decision.who)))
        try:
            update = validate_sheet_update(fields, plan)
        except _INPUT_ERRORS as error:
            return self._reject(context, project, error)

        stored = self._sheets.get_content(project.id) or {}
        baseline = self._plans.get(project.id)
        patch: dict[str, Any] = dict(update.fields)
        if update.plan is not None:
            patch[PLAN_KEY] = plan_content(update.plan)
        self._sheets.save_content(project.id, patch)

        if update.fields:
            self._record(
                context,
                code,
                "update",
                {name: stored.get(name) for name in update.fields},
                dict(update.fields),
            )
        if update.plan is not None:
            self._record(
                context,
                code,
                "recalculate_plan",
                stored.get(PLAN_KEY) or _baseline_content(baseline),
                patch[PLAN_KEY],
            )

        merged = {**stored, **patch}
        merged = {name: value for name, value in merged.items() if value is not None}
        sheet = build_sheet(
            project=project, plan=baseline, manual=merged, as_of=clock_day(self._clock())
        )
        # The editor passed the authority check and the project is in phase 1.
        can_promote = sheet.completion.percent == 100
        permissions = SheetPermissions(can_edit=True, can_promote=can_promote)
        return UpdateSheetResult(replace(sheet, permissions=permissions), None)

    def _record(self, context: RequestContext, code: str, action: str, old: Any, new: Any) -> None:
        audit(
            self._audit_log,
            context,
            entity="project_sheet",
            entity_id=code,
            action=action,
            old_value=old,
            new_value=new,
        )

    def _reject(
        self, context: RequestContext, project: SheetProject, error: Exception
    ) -> UpdateSheetResult:
        audit(
            self._audit_log,
            context,
            entity="project_sheet",
            entity_id=project.code,
            action="update",
            old_value={"phase": project.current_phase},
            new_value={"error": error.code},  # type: ignore[attr-defined]
            outcome=Outcome.REJECTED,
        )
        return UpdateSheetResult(None, error)

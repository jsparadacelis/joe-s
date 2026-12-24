"""Generate the draft of the current week (RGB-42).

The run is recorded before calling the model and closed afterwards, each in a short transaction:
none stays open during the call, and a process that dies leaves its trace. The answer is saved
only if it matches the data that were sent. Nothing here can change the state of a project.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any

from backend.app.access.application.guard import require
from backend.app.access.domain.actions import Action
from backend.app.access.domain.errors import NotPermitted
from backend.app.audit.application.record import audit
from backend.app.audit.domain.event import Outcome
from backend.app.audit.domain.ports import AuditLog
from backend.app.shared.clock import studio_today
from backend.app.study.domain.context import RequestContext
from backend.app.tasks.domain.commitment import week_start_of
from backend.app.weekly_report.application.gather_packet import GatherPacket
from backend.app.weekly_report.application.instructions import (
    INSTRUCTIONS,
    INSTRUCTIONS_VERSION,
)
from backend.app.weekly_report.domain.draft import Draft, DraftRejected, check_draft
from backend.app.weekly_report.domain.errors import (
    AiNotConfigured,
    AiUnavailable,
    DraftNotAccepted,
    GenerationInProgress,
    ReportAlreadyExists,
    ReportNotDraft,
    WeeklyReportError,
)
from backend.app.weekly_report.domain.packet import Packet
from backend.app.weekly_report.domain.ports import (
    AiRuns,
    DraftWriter,
    WeeklyReports,
    WriterFailure,
    WriterReply,
)
from backend.app.weekly_report.domain.report import NewRun, RunResult, WeeklyReport

AUDIT_ENTITY = "weekly_report"
GENERATE = "generate"
REGENERATE = "regenerate"
# Longer than the slowest call (its timeout and its retry), so a live run is never taken for dead.
STALE_AFTER = timedelta(minutes=15)

_UNAVAILABLE = frozenset(
    {"timeout", "connection", "rate_limited", "provider_error", "request_rejected"}
)


@dataclass(frozen=True)
class ReportStore:
    """What one short transaction works with."""

    reports: WeeklyReports
    runs: AiRuns
    audit_log: AuditLog


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


class GenerateWeeklyReport:
    def __init__(
        self,
        open_gather: Callable[[], AbstractContextManager[GatherPacket]],
        open_store: Callable[[], AbstractContextManager[ReportStore]],
        writer: DraftWriter,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._open_gather = open_gather
        self._open_store = open_store
        self._writer = writer
        self._clock = clock

    def execute(self, context: RequestContext, *, replace: bool = False) -> WeeklyReport:
        today = studio_today(self._clock())
        week = week_start_of(today)
        try:
            require(context, Action.MANAGE_WEEKLY_REPORT)
            with self._open_store() as store:
                _check_replaceable(store.reports.get(week), replace)
            with self._open_gather() as gather:
                packet = gather.execute(week, today)
            run_id = self._start(context, packet, replace)
        except (NotPermitted, WeeklyReportError) as error:
            self._audit_rejection(context, week, {"error": error.code})
            raise
        return self._draft(context, packet, run_id, replace)

    def _start(self, context: RequestContext, packet: Packet, replace: bool) -> str:
        now = self._clock()
        with self._open_store() as store:
            store.runs.interrupt_stale(packet.week_start, now - STALE_AFTER, now)
            run_id = store.runs.start(
                NewRun(
                    week_start=packet.week_start,
                    instructions_version=INSTRUCTIONS_VERSION,
                    requested_model=self._writer.model,
                    input=packet.to_payload(),
                    started_by=context.user_id,
                    started_at=now,
                )
            )
            if run_id is None:
                raise GenerationInProgress()
            # Another run may have finished since the first check: do not pay for a second one.
            _check_replaceable(store.reports.get(packet.week_start), replace)
        return run_id

    def _draft(
        self, context: RequestContext, packet: Packet, run_id: str, replace: bool
    ) -> WeeklyReport:
        reply: WriterReply | None = None
        try:
            reply = self._writer.write(INSTRUCTIONS, packet.to_payload())
            draft = check_draft(reply.text, packet)
            return self._save(context, packet.week_start, run_id, reply, draft, replace)
        except WriterFailure as failure:
            self._fail(context, packet, run_id, failure.reason, failure.detail, failure.reply)
            raise _error_of(failure) from None
        except DraftRejected as rejected:
            self._fail(context, packet, run_id, rejected.reason, rejected.detail, reply)
            raise DraftNotAccepted() from None
        except WeeklyReportError as error:
            self._fail(context, packet, run_id, error.code, "", reply)
            raise
        except Exception as error:
            # Only the type: the message of an unknown error may carry anything.
            detail = type(error).__name__
            self._fail(context, packet, run_id, "unexpected_error", detail, reply)
            raise

    def _save(
        self,
        context: RequestContext,
        week: date,
        run_id: str,
        reply: WriterReply,
        draft: Draft,
        replace: bool,
    ) -> WeeklyReport:
        now = self._clock()
        with self._open_store() as store:
            existing = store.reports.get(week, lock=True)
            _check_replaceable(existing, replace)
            if not store.runs.finish(run_id, _result(now, reply)):
                raise GenerationInProgress()  # taken for dead: another run owns the week
            report = store.reports.save_draft(week, _content(draft), run_id, now)
            if report is None:
                raise ReportNotDraft()
            audit(
                store.audit_log,
                context,
                entity=AUDIT_ENTITY,
                entity_id=week.isoformat(),
                action=GENERATE if existing is None else REGENERATE,
                version=report.version,
                new_value={
                    "run_id": run_id,
                    "instructions_version": INSTRUCTIONS_VERSION,
                    "model": reply.model,
                },
            )
        return report

    def _fail(
        self,
        context: RequestContext,
        packet: Packet,
        run_id: str,
        reason: str,
        detail: str,
        reply: WriterReply | None,
    ) -> None:
        with self._open_store() as store:
            store.runs.finish(run_id, _result(self._clock(), reply, reason, detail or None))
            _audit_rejected(
                store.audit_log, context, packet.week_start, {"error": reason, "run_id": run_id}
            )

    def _audit_rejection(self, context: RequestContext, week: date, value: dict[str, Any]) -> None:
        with self._open_store() as store:
            _audit_rejected(store.audit_log, context, week, value)


def _audit_rejected(
    log: AuditLog, context: RequestContext, week: date, value: dict[str, Any]
) -> None:
    audit(
        log,
        context,
        entity=AUDIT_ENTITY,
        entity_id=week.isoformat(),
        action=GENERATE,
        new_value=value,
        outcome=Outcome.REJECTED,
    )


def _check_replaceable(existing: WeeklyReport | None, replace: bool) -> None:
    if existing is None:
        return
    if not existing.is_draft:
        raise ReportNotDraft()
    if not replace:
        raise ReportAlreadyExists()


def _error_of(failure: WriterFailure) -> WeeklyReportError:
    if failure.reason == "not_configured":
        return AiNotConfigured()
    return AiUnavailable() if failure.reason in _UNAVAILABLE else DraftNotAccepted()


def _result(
    now: datetime,
    reply: WriterReply | None,
    reason: str | None = None,
    detail: str | None = None,
) -> RunResult:
    if reply is None:
        return RunResult(finished_at=now, failure_reason=reason, failure_detail=detail)
    return RunResult(
        finished_at=now,
        # Postgres text holds neither NUL nor lone surrogates.
        output=reply.text.replace("\x00", "").encode("utf-8", "replace").decode("utf-8"),
        model=reply.model,
        input_tokens=reply.input_tokens,
        output_tokens=reply.output_tokens,
        failure_reason=reason,
        failure_detail=detail,
    )


def _content(draft: Draft) -> dict[str, Any]:
    """The JSON stored with the report: codes and texts, never the names of the projects."""
    return {
        "summary": draft.summary,
        "sections": {
            section.value: [{"project_code": i.project_code, "text": i.text} for i in items]
            for section, items in draft.sections.items()
        },
        "unavailable": [
            {"project_code": u.project_code, "fields": list(u.fields), "text": u.text}
            for u in draft.unavailable
        ],
        "omitted": [
            {"section": section.value, "project_code": code} for section, code in draft.omitted
        ],
    }

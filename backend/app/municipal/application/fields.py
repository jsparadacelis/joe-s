"""Input validation and pause helpers shared by the municipal procedure use cases."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import date, datetime, timezone
from typing import Any

from backend.app.municipal.domain.errors import InvalidField
from backend.app.municipal.domain.ports import MunicipalProject
from backend.app.municipal.domain.procedure import (
    RequirementFields,
    parse_date,
    parse_requirement_fields,
)
from backend.app.shared.clock import studio_today
from backend.app.study.domain.context import RequestContext
from backend.app.timing.domain.pause import NewPause, Pause
from backend.app.timing.domain.ports import PauseRepository
from backend.app.timing.domain.time_tracking import PauseReason


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def studio_day(clock: Callable[[], datetime]) -> date:
    """The studio's «today» (Europe/Madrid) at the clock's instant."""
    return studio_today(clock())


def expected_resumption(data: Any, today: date) -> date:
    if not isinstance(data, Mapping):
        raise InvalidField("fields", "debe ser un objeto con los datos de la solicitud")
    value = data.get("expected_resumption")
    if value is None or (isinstance(value, str) and not value.strip()):
        raise InvalidField("expected_resumption", "es obligatorio")
    parsed = parse_date("expected_resumption", value)
    if parsed < today:
        raise InvalidField("expected_resumption", "no puede ser anterior a hoy")
    return parsed


def requirement_input(data: Any) -> tuple[RequirementFields, str | None]:
    if not isinstance(data, Mapping):
        raise InvalidField("fields", "debe ser un objeto con los datos del requerimiento")
    fields = parse_requirement_fields(
        description=data.get("description"),
        received_on=data.get("received_on"),
        due_on=data.get("due_on"),
        tasks=data.get("tasks"),
    )
    deliverable_id = data.get("deliverable_id")
    if deliverable_id is not None:
        if not isinstance(deliverable_id, str) or not deliverable_id.strip():
            raise InvalidField("deliverable_id", "debe ser un texto no vacío")
        deliverable_id = deliverable_id.strip()
    return fields, deliverable_id


def data_mapping(data: Any, message: str) -> Mapping[str, Any]:
    if not isinstance(data, Mapping):
        raise InvalidField("fields", message)
    return data


def pause_snapshot(pause: Pause | None) -> dict[str, Any] | None:
    if pause is None:
        return None
    return {
        "id": pause.id,
        "phase": pause.phase,
        "reason": pause.reason.value,
        "started_on": pause.started_on.isoformat(),
        "expected_resumption": pause.expected_resumption.isoformat(),
        "resumed_on": None if pause.resumed_on is None else pause.resumed_on.isoformat(),
    }


def open_authority_pause(
    pauses: PauseRepository,
    project: MunicipalProject,
    *,
    expected: date,
    context: RequestContext,
    today: date,
) -> Pause:
    pause = pauses.add(
        NewPause(
            study_id=project.study_id,
            project_id=project.id,
            phase=project.current_phase,
            reason=PauseReason.AUTHORITY_WAIT,
            started_on=today,
            expected_resumption=expected,
            opened_by=context.user_id,
        )
    )
    pauses.set_paused(project.id, True)
    return pause


def close_authority_pause(
    pauses: PauseRepository,
    project_id: str,
    *,
    context: RequestContext,
    today: date,
) -> Pause | None:
    """Close only an open `authority_wait` pause; another reason is left untouched."""
    open_pause = pauses.get_open_pause(project_id)
    if open_pause is None or open_pause.reason is not PauseReason.AUTHORITY_WAIT:
        return None
    closed = pauses.close(open_pause.id, today, context.user_id)
    pauses.set_paused(project_id, False)
    return closed

"""The clock of the current phase as one SQL fragment, shared by every read model.

`timing` owns the calculation (`phase_consumption`) and the data it needs: the baseline plan, the
last successful promotion into the current phase and the pauses of that phase. The fragment
adds them to a query over `projects <alias>`, so a list keeps its single query and stays under the
transaction's RLS. Built from the domain enums, never from literals.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from backend.app.lifecycle.domain.promotion import Action, PromotionOutcome
from backend.app.timing.domain.time_tracking import PauseReason, PauseSpan
from backend.app.timing.domain.traffic_light import PhaseClock

_ALIAS = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")

PHASE_CLOCK_COLUMNS = (
    "pcl_plan.weeks, pcl_entry.entered_at, pcl_pauses.started, pcl_pauses.resumed, "
    "pcl_pauses.reasons"
)


def phase_clock_joins(alias: str) -> str:
    """`LEFT JOIN`s for `FROM projects <alias>`: one row per project, never duplicated.

    The plan is unique per project; the entry is an aggregate; the pauses are aggregated into
    parallel arrays. Pauses of other phases are left out: only the current phase's clock counts.
    """
    if not _ALIAS.fullmatch(alias):
        raise ValueError(f"not a plain SQL identifier: {alias!r}")
    return (
        f"LEFT JOIN project_plans pcl_plan ON pcl_plan.project_id = {alias}.id "
        "LEFT JOIN LATERAL (SELECT max(entered.created_at) AS entered_at FROM promotions entered "
        f"WHERE entered.project_id = {alias}.id "
        f"AND entered.action = '{Action.PROMOTE.value}' "
        f"AND entered.outcome = '{PromotionOutcome.OK.value}' "
        f"AND entered.to_phase = {alias}.current_phase) pcl_entry ON true "
        "LEFT JOIN LATERAL (SELECT array_agg(paused.started_on ORDER BY paused.started_on, "
        "paused.created_at) AS started, "
        "array_agg(paused.resumed_on ORDER BY paused.started_on, paused.created_at) AS resumed, "
        "array_agg(paused.reason ORDER BY paused.started_on, paused.created_at) AS reasons "
        f"FROM pauses paused WHERE paused.project_id = {alias}.id "
        f"AND paused.phase = {alias}.current_phase) pcl_pauses ON true"
    )


def phase_clock_from_row(current_phase: int, columns: Sequence) -> PhaseClock | None:
    """The clock from the values of `PHASE_CLOCK_COLUMNS`; None without an entry or a plan."""
    weeks, entered_at, started, resumed, reasons = columns
    if current_phase < 1 or weeks is None or entered_at is None:
        return None
    pauses = tuple(
        PauseSpan(start, end, PauseReason(reason))
        for start, end, reason in zip(started or (), resumed or (), reasons or (), strict=True)
    )
    return PhaseClock(
        phase=current_phase, entered_at=entered_at, plan_weeks=tuple(weeks), pauses=pauses
    )

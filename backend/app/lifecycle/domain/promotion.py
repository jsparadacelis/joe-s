"""Record of a promotion, hold or do-not-pursue decision."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from backend.app.lifecycle.domain.phases import LAST_PHASE, validate_phase

# The only phase where a project can be discarded (do not pursue): the opportunity.
DISCARDABLE_PHASE = 0


class Action(str, Enum):
    PROMOTE = "promote"
    HOLD = "hold"
    DO_NOT_PURSUE = "do_not_pursue"


class PromotionOutcome(str, Enum):
    OK = "ok"
    REJECTED = "rejected"


@dataclass(frozen=True, kw_only=True)
class Promotion:
    study_id: str
    project_id: str
    action: Action
    from_phase: int
    to_phase: int | None = None
    user_id: str
    reason: str | None = None
    outcome: PromotionOutcome = PromotionOutcome.OK
    # When the decision happened; None leaves it to the database clock (`now()`).
    recorded_at: datetime | None = None

    def __post_init__(self) -> None:
        validate_phase(self.from_phase)
        if self.action is Action.PROMOTE:
            if self.from_phase >= LAST_PHASE or self.to_phase != self.from_phase + 1:
                raise ValueError("promote only advances to the next phase")
            return
        if self.to_phase is not None:
            raise ValueError(f"{self.action.value} has no target phase")
        if not (self.reason or "").strip():
            raise ValueError(f"{self.action.value} requires a reason")
        if self.action is Action.DO_NOT_PURSUE and self.from_phase != DISCARDABLE_PHASE:
            raise ValueError("do_not_pursue is only possible in phase 0 (Opportunity)")


def discards_project(current_phase: int, action: Action, outcome: PromotionOutcome) -> bool:
    """Whether a recorded decision keeps the project out of the study's lists (RGB-11).

    Only a successful do-not-pursue decision does, and only while the project is still an
    opportunity: a discarded opportunity that is promoted later is pursued again. A scoring that
    merely recommends not pursuing, a rejected attempt, a hold or a promotion never do. The
    portfolio and the to-promote list apply it through
    `lifecycle.infrastructure.pursued.pursued_project`.
    """
    return (
        current_phase == DISCARDABLE_PHASE
        and action is Action.DO_NOT_PURSUE
        and outcome is PromotionOutcome.OK
    )

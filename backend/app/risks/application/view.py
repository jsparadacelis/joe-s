"""How risks and decisions are shown: their data plus what the person asking may do."""

from __future__ import annotations

from dataclasses import dataclass

from backend.app.risks.domain.decision import DecisionRecord
from backend.app.risks.domain.errors import RiskError
from backend.app.risks.domain.risk import Risk, RiskPermissions, permissions_for


@dataclass(frozen=True)
class RiskView:
    risk: Risk
    permissions: RiskPermissions


@dataclass(frozen=True)
class RiskResult:
    risk: RiskView | None
    error: RiskError | None


@dataclass(frozen=True)
class DecisionView:
    decision: DecisionRecord
    can_supersede: bool


@dataclass(frozen=True)
class DecisionResult:
    decision: DecisionView | None
    error: RiskError | None


def risk_view(risk: Risk, *, editor: bool) -> RiskView:
    return RiskView(risk, permissions_for(risk, can_edit_project=editor))


def decision_view(decision: DecisionRecord, *, editor: bool) -> DecisionView:
    """Only the latest of a chain may be superseded, and only by the team that edits."""
    return DecisionView(decision, editor and decision.superseded_by is None)

"""Ports of the risks context (RGB-39)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from backend.app.risks.domain.decision import DecisionRecord
from backend.app.risks.domain.risk import AlertRef, Risk


@dataclass(frozen=True)
class RiskProject:
    id: str
    code: str
    current_phase: int


class RiskRepository(Protocol):
    def get_project(self, code: str, *, lock: bool = False) -> RiskProject | None:
        """The project of the study; `lock` serializes concurrent writers until commit."""
        ...

    def list(self, project_id: str) -> list[Risk]:
        """The risks and issues of the project, in creation order, with `issue_id` filled."""
        ...

    def get(self, project_id: str, risk_id: str, *, lock: bool = False) -> Risk | None: ...

    def add(self, project_id: str, risk: Risk) -> Risk:
        """Insert the item and return it with the id assigned by the database."""
        ...

    def save(self, risk: Risk) -> None:
        """Update the mutable fields (never the kind, the origin nor the link)."""
        ...

    def is_member(self, member_id: str) -> bool:
        """Whether this is a non-revoked member of the current study."""
        ...

    def has_pending_alert(self, project_id: str, alert_code: str) -> bool:
        """Whether a proposed or open risk of the project already comes from that alert."""
        ...


class DecisionRepository(Protocol):
    def get_project(self, code: str, *, lock: bool = False) -> RiskProject | None: ...

    def list(self, project_id: str) -> list[DecisionRecord]:
        """By decision date, then creation, with `superseded_by` filled."""
        ...

    def get(
        self, project_id: str, decision_id: str, *, lock: bool = False
    ) -> DecisionRecord | None: ...

    def add(self, project_id: str, decision: DecisionRecord) -> DecisionRecord:
        """Insert the decision (insert-only table) and return it with its database id."""
        ...


class ActiveAlerts(Protocol):
    def alerts_of(self, project_id: str) -> list[AlertRef]:
        """The cross-data alerts in force for the project, recalculated on every call."""
        ...

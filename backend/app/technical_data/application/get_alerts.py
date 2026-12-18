"""Read the cross-data alerts of a project: any member of the study, in any phase.

Computed on every read from the current values and the project sheet, so an alert disappears
once its cause is fixed. Read only: nothing is written, so nothing is audited, and an alert never
changes a datum or a state.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from backend.app.study.domain.context import RequestContext
from backend.app.technical_data.domain.alerts import (
    Alert,
    AlertConfig,
    ProjectFacts,
    evaluate_alerts,
)
from backend.app.technical_data.domain.catalog import Source
from backend.app.technical_data.domain.errors import ProjectNotFound
from backend.app.technical_data.domain.ports import (
    ProjectFactsReader,
    TechnicalDataRepository,
    TechnicalProjects,
)
from backend.app.technical_data.domain.technical_data import TechnicalData


def sheet_alerts(
    sheet: TechnicalData, facts: ProjectFacts, config: AlertConfig | None = None
) -> list[Alert]:
    """The alerts in force for a project, from its saved data and what its sheet says."""
    values = {d.field_id: d.value for d in sheet.data}
    by_hand = {d.field_id for d in sheet.data if d.edited or d.source is Source.MANUAL}
    return evaluate_alerts(values, facts, config or AlertConfig(), by_hand)


@dataclass(frozen=True)
class AlertsAnswer:
    alerts: list[Alert] = field(default_factory=list)
    error: Exception | None = None


class GetAlerts:
    def __init__(
        self,
        projects: TechnicalProjects,
        data: TechnicalDataRepository,
        facts: ProjectFactsReader,
        config: AlertConfig | None = None,
    ) -> None:
        self._projects = projects
        self._data = data
        self._facts = facts
        self._config = config or AlertConfig()

    def execute(self, context: RequestContext, code: str) -> AlertsAnswer:
        project = self._projects.find(code, lock=False)
        if project is None:
            return AlertsAnswer(error=ProjectNotFound())
        sheet = self._data.load(project.id)
        facts = self._facts.facts_of(project.id)
        return AlertsAnswer(alerts=sheet_alerts(sheet, facts, self._config))

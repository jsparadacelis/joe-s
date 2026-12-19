"""In-memory adapters of the opportunity context ports (scoring, plans, settings).

They mirror the Postgres adapters of `opportunity.infrastructure`: every adapter is scoped to
one study, inserts scorings and plans immutably and derives the next version just like the
unique (project_id, version) sequence does.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from backend.app.opportunity.domain.plan import ProjectType, Scale
from backend.app.opportunity.domain.project_plan import (
    ConfirmedPlan,
    NewProjectPlan,
    StartableProject,
)
from backend.app.opportunity.domain.scoring import (
    Criterion,
    NewScoring,
    Recommendation,
    ScorableProject,
    Scoring,
    ScoringSettings,
)
from backend.tests.support.in_memory import DeliverableRow, FakeDatabase, ProjectRow, RowRefused


def add_opportunity(
    db: FakeDatabase,
    study_id: str,
    code: str,
    *,
    project_type: str | ProjectType = "industrial",
    client: str = "Client (sample)",
    location: str = "Town (sample)",
    owner: str = "sample-user",
    phase: int = 0,
    name: str = "Warehouse (sample)",
) -> ProjectRow:
    project = db.add_project(study_id, code, phase=phase, name=name)
    value = project_type.value if isinstance(project_type, ProjectType) else project_type
    db.opportunities[project.id] = {
        "project_type": value,
        "client": client,
        "location": location,
        "owner": owner,
    }
    return project


class FakePlanSettings:
    def __init__(self, db: FakeDatabase, study_id: str) -> None:
        self._db = db
        self._study_id = study_id

    def get_templates(self) -> dict[ProjectType, tuple[int, ...]]:
        return dict(self._db.plan_templates.get(self._study_id, {}))

    def get_scale_factors(self) -> dict[Scale, Decimal]:
        return dict(self._db.plan_scale_factors.get(self._study_id, {}))

    def save_template(self, project_type: ProjectType, weeks: tuple[int, ...]) -> None:
        self._db.plan_templates.setdefault(self._study_id, {})[project_type] = tuple(weeks)

    def save_scale_factor(self, scale: Scale, factor: Decimal) -> None:
        self._db.plan_scale_factors.setdefault(self._study_id, {})[scale] = factor


class FakeScoringSettings:
    def __init__(self, db: FakeDatabase, study_id: str) -> None:
        self._db = db
        self._study_id = study_id

    def get(self) -> ScoringSettings | None:
        return self._db.scoring_settings.get(self._study_id)

    def save(self, settings: ScoringSettings) -> None:
        self._db.scoring_settings[self._study_id] = settings


class FakeScorings:
    def __init__(self, db: FakeDatabase, study_id: str) -> None:
        self._db = db
        self._study_id = study_id

    def _owns(self, project_id: str) -> bool:
        project = self._db.projects.get(project_id)
        return project is not None and project.study_id == self._study_id

    def get_project(self, code: str, *, lock: bool = True) -> ScorableProject | None:
        project = self._db.project_by_code(self._study_id, code)
        if project is None:
            return None
        return ScorableProject(project.id, project.study_id, project.code, project.current_phase)

    def add(self, new: NewScoring) -> Scoring:
        if new.study_id != self._study_id or not self._owns(new.project_id):
            raise RowRefused(new.project_id)
        versions = self._db.scorings.setdefault(new.project_id, [])
        saved = Scoring(
            project_code=new.project_code,
            version=len(versions) + 1,
            ratings=dict(new.ratings),
            weights=dict(new.weights),
            threshold=new.threshold,
            score=new.score,
            recommendation=new.recommendation,
            scored_by=new.scored_by,
            scored_at=datetime.now(timezone.utc),
        )
        versions.append(saved)
        return saved

    def latest(self, project_id: str) -> Scoring | None:
        if not self._owns(project_id):
            return None
        versions = self._db.scorings.get(project_id, [])
        return versions[-1] if versions else None

    def history(self, project_id: str) -> list[Scoring]:
        if not self._owns(project_id):
            return []
        return list(reversed(self._db.scorings.get(project_id, [])))


class FakeProjectPlans:
    def __init__(self, db: FakeDatabase, study_id: str) -> None:
        self._db = db
        self._study_id = study_id

    def _owns(self, project_id: str) -> bool:
        project = self._db.projects.get(project_id)
        return project is not None and project.study_id == self._study_id

    def get_project(self, code: str, *, lock: bool = True) -> StartableProject | None:
        project = self._db.project_by_code(self._study_id, code)
        if project is None:
            return None
        opportunity = self._db.opportunities.get(project.id)
        if opportunity is None:
            return None
        return StartableProject(
            project.id,
            project.study_id,
            project.code,
            project.current_phase,
            ProjectType(opportunity["project_type"]),
            opportunity["client"],
            opportunity["location"],
        )

    def get(self, project_id: str) -> ConfirmedPlan | None:
        if not self._owns(project_id):
            return None
        return self._db.project_plans.get(project_id)

    def add(self, new: NewProjectPlan) -> ConfirmedPlan:
        project = self._db.projects.get(new.project_id)
        if new.study_id != self._study_id or project is None or project.study_id != self._study_id:
            raise RowRefused(new.project_id)
        confirmed = ConfirmedPlan(
            project_code=project.code,
            project_type=new.project_type,
            scale=new.scale,
            weeks=tuple(new.weeks),
            confirmed_by=new.confirmed_by,
            confirmed_at=datetime.now(timezone.utc),
        )
        self._db.project_plans[new.project_id] = confirmed
        return confirmed

    def save_exit_content(self, project_id: str, content: dict[str, Any]) -> None:
        if not self._owns(project_id):
            return
        self._db.exit_deliverables[(project_id, 0)] = DeliverableRow(dict(content), True, True)


def score_rows(scoring: Scoring) -> dict[str, Any]:
    return {
        "version": scoring.version,
        "ratings": {c.value: r for c, r in scoring.ratings.items()},
        "weights": {c.value: float(w) for c, w in scoring.weights.items()},
        "threshold": scoring.threshold,
        "score": float(scoring.score),
        "recommendation": Recommendation(scoring.recommendation).value,
    }


def default_scoring_settings() -> ScoringSettings:
    return ScoringSettings(
        weights={c: Decimal(1) for c in Criterion},
        threshold=60,
    )

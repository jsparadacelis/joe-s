"""In-memory adapters of the domain ports for route tests that need no database.

Each fake mirrors the Postgres adapter it replaces, including the row-level security of the
study: every repository is built for one study and only sees its rows. The shared contract tests
run the same scenarios against these fakes and the Postgres adapters.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timezone
from typing import Any

from backend.app.access.domain.project_roles import ProjectRole
from backend.app.audit.domain.event import AuditEvent
from backend.app.briefing.domain.brief import BRIEF_KEY, BRIEF_PHASE
from backend.app.briefing.domain.ports import BriefProject
from backend.app.lifecycle.domain.deliverable import ExitDeliverable
from backend.app.lifecycle.domain.frozen_version import FrozenVersion
from backend.app.lifecycle.domain.next_milestone import NextMilestone
from backend.app.lifecycle.domain.project import Project
from backend.app.lifecycle.domain.promotion import Action, Promotion, PromotionOutcome
from backend.app.preliminary.domain.ports import PackageProject
from backend.app.preliminary.domain.preliminary_package import PRELIMINARY_PHASE
from backend.app.technical_data.domain.catalog import Source
from backend.app.technical_data.domain.datum import TechnicalDatum
from backend.app.technical_data.domain.ports import QueryRecord
from backend.app.technical_data.domain.technical_data import TechnicalData


class RowRefused(Exception):
    """A write that Postgres refuses: a row of another study (composite foreign key to the
    project) or a row whose `study_id` is not the study of the transaction (row-level security).
    """


@dataclass
class ProjectRow:
    id: str
    study_id: str
    code: str
    name: str
    current_phase: int
    active: bool = False
    paused: bool = False
    responsible_id: str | None = None
    next_milestone: str | None = None
    next_milestone_on: date | None = None
    wip_limit: int = 4


@dataclass
class DeliverableRow:
    content: dict[str, Any] = field(default_factory=dict)
    complete: bool = False
    approved: bool = False


@dataclass
class FrozenRow:
    study_id: str
    project_id: str
    phase: int
    version: int
    content: dict[str, Any]
    frozen_by: str


@dataclass
class ModuleFields:
    """Fields of the table that is saved whole, as in the Postgres ON CONFLICT replacement."""

    content: dict[str, Any] = field(default_factory=dict)


class FakeDatabase:
    """The state of every context, shared by the repositories of one fake app."""

    def __init__(self) -> None:
        self.studies: dict[str, str] = {}
        self.projects: dict[str, ProjectRow] = {}
        self.exit_deliverables: dict[tuple[str, int], DeliverableRow] = {}
        self.preliminary_packages: dict[str, dict[str, Any]] = {}
        self.frozen_versions: list[FrozenRow] = []
        self.promotions: list[Promotion] = []
        self.audit_events: list[AuditEvent] = []
        self.technical_data: dict[tuple[str, str], TechnicalDatum] = {}
        self.technical_queries: dict[str, QueryRecord] = {}
        self.project_roles: dict[tuple[str, str], frozenset[ProjectRole]] = {}
        self.opportunities: dict[str, dict[str, Any]] = {}
        self.scoring_settings: dict[str, Any] = {}
        self.scorings: dict[str, list[Any]] = {}
        self.project_plans: dict[str, Any] = {}
        self.plan_templates: dict[str, dict[Any, tuple[int, ...]]] = {}
        self.plan_scale_factors: dict[str, dict[Any, Any]] = {}
        # Documentary contexts (`fake_documents`), keyed by id in creation order.
        self.deliverables: dict[str, Any] = {}
        self.deliverable_versions: dict[str, list[Any]] = {}
        self.change_requests: dict[str, Any] = {}
        # Risks context (`fake_risks`) and the study members: id -> (study_id, status).
        self.risks: dict[str, Any] = {}
        self.decisions: dict[str, Any] = {}
        self.study_members: dict[str, tuple[str, str]] = {}
        # Municipal procedure (`fake_municipal`), keyed by procedure id, and the timing pauses,
        # keyed by pause id in opening order.
        self.municipal_procedures: dict[str, Any] = {}
        self.pauses: dict[str, Any] = {}
        # Tasks context (`fake_tasks`), keyed by id in creation order.
        self.project_tasks: dict[str, Any] = {}
        self.task_commitments: dict[str, Any] = {}
        self._next_project = 1

    def add_study(self, study_id: str, name: str = "Study (sample)") -> None:
        self.studies[study_id] = name

    def add_project(
        self,
        study_id: str,
        code: str,
        *,
        phase: int = 0,
        name: str = "House (sample)",
        project_id: str | None = None,
        paused: bool = False,
        active: bool = False,
        responsible_id: str | None = None,
        next_milestone: str | None = None,
        next_milestone_on: date | None = None,
        wip_limit: int = 4,
    ) -> ProjectRow:
        if study_id not in self.studies:
            self.add_study(study_id)
        if project_id is None:
            project_id = f"00000000-0000-0000-0000-{self._next_project:012d}"
            self._next_project += 1
        row = ProjectRow(
            id=project_id,
            study_id=study_id,
            code=code,
            name=name,
            current_phase=phase,
            active=active,
            paused=paused,
            responsible_id=responsible_id,
            next_milestone=next_milestone,
            next_milestone_on=next_milestone_on,
            wip_limit=wip_limit,
        )
        self.projects[project_id] = row
        return row

    def add_member(self, study_id: str, status: str = "active") -> str:
        member_id = str(uuid.uuid4())
        self.study_members[member_id] = (study_id, status)
        return member_id

    def project_by_code(self, study_id: str, code: str) -> ProjectRow | None:
        return next(
            (
                project
                for project in self.projects.values()
                if project.study_id == study_id and project.code == code
            ),
            None,
        )

    def set_roles(self, project_id: str, user_id: str, *roles: ProjectRole) -> None:
        self.project_roles[(project_id, user_id)] = frozenset(roles)

    def set_deliverable(
        self,
        project_id: str,
        phase: int,
        *,
        content: dict[str, Any] | None = None,
        complete: bool = False,
        approved: bool = False,
    ) -> None:
        self.exit_deliverables[(project_id, phase)] = DeliverableRow(
            deepcopy(content or {}), complete, approved
        )

    def set_brief(self, project_id: str, brief: dict[str, Any]) -> None:
        self.set_deliverable(project_id, BRIEF_PHASE, content={BRIEF_KEY: deepcopy(brief)})

    def set_package(self, project_id: str, package: dict[str, Any]) -> None:
        self.preliminary_packages[project_id] = deepcopy(package)

    def add_technical_datum(
        self,
        project_id: str,
        field_id: str,
        value: str,
        *,
        source: Source = Source.MANUAL,
        original: str | None = None,
        verified: bool = False,
    ) -> None:
        self.technical_data[(project_id, field_id)] = TechnicalDatum(
            field_id, value, source, original, verified
        )

    def set_query(self, project_id: str, cadastral_reference: str, queried_at: datetime) -> None:
        self.technical_queries[project_id] = QueryRecord(cadastral_reference, queried_at)

    def frozen_of(self, project_id: str, phase: int) -> list[FrozenRow]:
        return [
            row
            for row in self.frozen_versions
            if row.project_id == project_id and row.phase == phase
        ]

    def audit_tuples(self, study_id: str | None = None) -> list[tuple[Any, ...]]:
        return [
            (
                event.entity,
                event.entity_id,
                event.action,
                event.outcome.value,
                event.old_value,
                event.new_value,
                event.version,
            )
            for event in self.audit_events
            if study_id is None or event.study_id == study_id
        ]

    @contextmanager
    def transaction(self) -> Iterator[FakeDatabase]:
        """Snapshots the state and restores it if the unit of work raises, like a rollback."""
        saved = deepcopy(self.__dict__)
        try:
            yield self
        except BaseException:
            self.__dict__.clear()
            self.__dict__.update(saved)
            raise


class FakeAuditLog:
    def __init__(self, db: FakeDatabase, study_id: str) -> None:
        self._db = db
        self._study_id = study_id

    def record(self, event: AuditEvent) -> None:
        if event.study_id != self._study_id:
            raise RowRefused(event.study_id)
        self._db.audit_events.append(deepcopy(event))


class FakeProjectRoleReader:
    def __init__(self, db: FakeDatabase, study_id: str) -> None:
        self._db = db
        self._study_id = study_id

    def roles_of(self, project_id: str, user_id: str) -> frozenset[ProjectRole]:
        project = self._db.projects.get(project_id)
        if project is None or project.study_id != self._study_id:
            return frozenset()
        return self._db.project_roles.get((project_id, user_id), frozenset())


class FakeTechnicalData:
    def __init__(self, db: FakeDatabase, study_id: str) -> None:
        self._db = db
        self._study_id = study_id

    def _owns(self, project_id: str) -> bool:
        project = self._db.projects.get(project_id)
        return project is not None and project.study_id == self._study_id

    def _own(self, project_id: str) -> None:
        if not self._owns(project_id):
            raise RowRefused(project_id)

    def load(self, project_id: str) -> TechnicalData:
        if not self._owns(project_id):
            return TechnicalData.from_rows([])
        rows = [datum for (pid, _), datum in self._db.technical_data.items() if pid == project_id]
        return TechnicalData.from_rows(rows)

    def save(self, project_id: str, data: Iterable[TechnicalDatum]) -> None:
        self._own(project_id)
        for datum in data:
            self._db.technical_data[(project_id, datum.field_id)] = deepcopy(datum)

    def last_query(self, project_id: str) -> QueryRecord | None:
        if not self._owns(project_id):
            return None
        return self._db.technical_queries.get(project_id)

    def record_query(self, project_id: str, cadastral_reference: str, queried_at: datetime) -> None:
        self._own(project_id)
        self._db.technical_queries[project_id] = QueryRecord(cadastral_reference, queried_at)


class FakeBriefs:
    def __init__(self, db: FakeDatabase, study_id: str) -> None:
        self._db = db
        self._study_id = study_id

    def _project(self, code: str) -> ProjectRow | None:
        return self._db.project_by_code(self._study_id, code)

    def get_project(self, code: str, *, lock: bool = False) -> BriefProject | None:
        project = self._project(code)
        if project is None:
            return None
        return BriefProject(project.id, project.code, project.current_phase)

    def get_brief(self, project_id: str) -> dict[str, Any]:
        project = self._db.projects.get(project_id)
        if project is None or project.study_id != self._study_id:
            return {}
        row = self._db.exit_deliverables.get((project_id, BRIEF_PHASE))
        if row is None:
            return {}
        return deepcopy(row.content.get(BRIEF_KEY) or {})

    def save_brief(self, project_id: str, brief: dict[str, Any]) -> None:
        project = self._db.projects.get(project_id)
        if project is None or project.study_id != self._study_id:
            return
        row = self._db.exit_deliverables.setdefault((project_id, BRIEF_PHASE), DeliverableRow())
        row.content[BRIEF_KEY] = deepcopy(brief)

    def finalize(self, project_id: str, content: dict[str, Any]) -> None:
        project = self._db.projects.get(project_id)
        if project is None or project.study_id != self._study_id:
            return
        self._db.exit_deliverables[(project_id, BRIEF_PHASE)] = DeliverableRow(
            deepcopy(content), True, True
        )

    def get_frozen(self, project_id: str, phase: int) -> dict[str, Any] | None:
        project = self._db.projects.get(project_id)
        if project is None or project.study_id != self._study_id:
            return None
        rows = self._db.frozen_of(project_id, phase)
        if not rows:
            return None
        return deepcopy(max(rows, key=lambda row: row.version).content)


class FakePreliminaryPackages:
    def __init__(self, db: FakeDatabase, study_id: str) -> None:
        self._db = db
        self._study_id = study_id

    def get_project(self, code: str, *, lock: bool = False) -> PackageProject | None:
        project = self._db.project_by_code(self._study_id, code)
        if project is None:
            return None
        return PackageProject(project.id, project.code, project.current_phase)

    def get_package(self, project_id: str) -> dict[str, Any]:
        project = self._db.projects.get(project_id)
        if project is None or project.study_id != self._study_id:
            return {}
        return deepcopy(self._db.preliminary_packages.get(project_id, {}))

    def save_package(self, project_id: str, package: dict[str, Any]) -> None:
        project = self._db.projects.get(project_id)
        if project is None or project.study_id != self._study_id:
            return
        self._db.preliminary_packages[project_id] = deepcopy(package)

    def finalize(self, project_id: str, content: dict[str, Any]) -> None:
        project = self._db.projects.get(project_id)
        if project is None or project.study_id != self._study_id:
            return
        self._db.exit_deliverables[(project_id, PRELIMINARY_PHASE)] = DeliverableRow(
            deepcopy(content), True, True
        )

    def get_frozen(self, project_id: str, phase: int) -> dict[str, Any] | None:
        project = self._db.projects.get(project_id)
        if project is None or project.study_id != self._study_id:
            return None
        rows = self._db.frozen_of(project_id, phase)
        if not rows:
            return None
        return deepcopy(max(rows, key=lambda row: row.version).content)


class FakeLifecycle:
    def __init__(self, db: FakeDatabase, study_id: str) -> None:
        self._db = db
        self._study_id = study_id

    def _own_project(self, project_id: str) -> ProjectRow | None:
        project = self._db.projects.get(project_id)
        if project is None or project.study_id != self._study_id:
            return None
        return project

    def get_project(self, code: str, *, lock: bool = True) -> Project | None:
        row = self._db.project_by_code(self._study_id, code)
        if row is None:
            return None
        return Project(
            id=row.id,
            study_id=row.study_id,
            code=row.code,
            name=row.name,
            current_phase=row.current_phase,
            active=row.active,
            paused=row.paused,
            responsible_id=row.responsible_id,
            next_milestone=row.next_milestone,
            next_milestone_on=row.next_milestone_on,
        )

    def get_deliverable(self, project_id: str, phase: int) -> ExitDeliverable | None:
        if self._own_project(project_id) is None:
            return None
        row = self._db.exit_deliverables.get((project_id, phase))
        if row is None:
            return None
        return ExitDeliverable(phase, deepcopy(row.content), row.complete, row.approved)

    def next_version(self, project_id: str, phase: int) -> int:
        if self._own_project(project_id) is None:
            return 1
        rows = self._db.frozen_of(project_id, phase)
        return max((row.version for row in rows), default=0) + 1

    def _refuse_foreign(self, study_id: str, project_id: str) -> None:
        if study_id != self._study_id or self._own_project(project_id) is None:
            raise RowRefused(project_id)

    def freeze(self, version: FrozenVersion) -> None:
        self._refuse_foreign(version.study_id, version.project_id)
        self._db.frozen_versions.append(
            FrozenRow(
                version.study_id,
                version.project_id,
                version.phase,
                version.version,
                deepcopy(version.content),
                version.frozen_by,
            )
        )

    def discarding_decision(self, project_id: str) -> Promotion | None:
        if self._own_project(project_id) is None:
            return None
        found = [
            promotion
            for promotion in self._db.promotions
            if promotion.project_id == project_id
            and promotion.action is Action.DO_NOT_PURSUE
            and promotion.outcome is PromotionOutcome.OK
        ]
        return max(found, key=lambda promotion: promotion.recorded_at, default=None)

    def record_promotion(self, promotion: Promotion) -> None:
        self._refuse_foreign(promotion.study_id, promotion.project_id)
        # Like `coalesce(recorded_at, now())`: the database clock stamps undated decisions.
        recorded_at = promotion.recorded_at or datetime.now(timezone.utc)
        self._db.promotions.append(replace(promotion, recorded_at=recorded_at))

    def change_phase(self, project_id: str, phase: int) -> None:
        project = self._own_project(project_id)
        if project is not None:
            project.current_phase = phase

    def open_deliverable(self, project_id: str, phase: int) -> None:
        if self._own_project(project_id) is None:
            return
        self._db.exit_deliverables.setdefault((project_id, phase), DeliverableRow())

    def set_next_milestone(self, project_id: str, milestone: NextMilestone) -> None:
        project = self._own_project(project_id)
        if project is not None:
            project.next_milestone = milestone.name
            project.next_milestone_on = milestone.due_on

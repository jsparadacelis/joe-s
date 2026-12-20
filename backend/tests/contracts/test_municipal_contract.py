"""Contract of the municipal procedure repositories (RGB-37): `fake_municipal` against
`PostgresMunicipal` and `PostgresPauses`."""

from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import pytest

from backend.app.deliverables.domain.deliverable import Deliverable, DocumentStatus, Transition
from backend.app.municipal.domain.errors import (
    IssuedDeliverableMissing,
    ProcedureNotFound,
    ProjectNotFound,
)
from backend.app.municipal.domain.ports import IssuedDeliverableRef, MunicipalProject
from backend.app.municipal.domain.procedure import (
    MunicipalProcedure,
    MunicipalStatus,
    RequirementStatus,
)
from backend.app.timing.domain.pause import NewPause
from backend.app.timing.domain.time_tracking import PauseReason
from backend.tests.contracts.conftest import STUDY_A, STUDY_B, USER

CODE = "PRY-2026-001"
OTHER = "PRY-2026-002"
UNKNOWN = "00000000-0000-0000-0000-000000000000"
LINK = "https://drive.example.test/folders/sample"
PRESENTED = date(2026, 12, 1)
ISSUED_AT = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
NOW = datetime(2026, 12, 15, 10, 0, tzinfo=timezone.utc)


def a_deliverable(project, *, issued=True, at=ISSUED_AT):
    deliverable = Deliverable.create(
        project_id=project, name="Proyecto básico (sample)", folder_link=LINK, phase=4, author=USER
    )
    if issued:
        for transition in (Transition.SUBMIT, Transition.APPROVE, Transition.ISSUE):
            deliverable = deliverable.transition(transition, actor="signer", at=at)
    return deliverable


def add_deliverable(backend, project, study_id=STUDY_A, **options):
    with backend.unit(study_id) as repos:
        return repos.deliverables.add(project, a_deliverable(project, **options)).id


def present(backend, project, study_id=STUDY_A):
    with backend.unit(study_id) as repos:
        return repos.municipal.add(
            project, MunicipalProcedure.present(project_id=project, presented_on=PRESENTED)
        )


def require(procedure, deliverable, tasks=("Memoria (sample)", "Plano 3 (sample)")):
    return procedure.register_requirement(
        description="Falta la accesibilidad (sample)",
        received_on=date(2026, 12, 10),
        due_on=date(2027, 1, 10),
        tasks=tasks,
        issued_deliverable_id=deliverable,
        issued_version=1,
        correction_deliverable_id=deliverable,
        correction_version=2,
        now=date(2026, 12, 10),
    )


def a_pause(project, reason=PauseReason.AUTHORITY_WAIT, started_on=PRESENTED, study_id=STUDY_A):
    return NewPause(
        study_id=study_id,
        project_id=project,
        phase=4,
        reason=reason,
        started_on=started_on,
        expected_resumption=started_on + timedelta(days=30),
        opened_by=USER,
    )


class TestProcedure:
    def test_gets_the_project_by_code_only_in_its_study(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)

        with backend.unit(STUDY_A) as repos:
            found = repos.municipal.get_project(CODE, lock=True)
        with backend.unit(STUDY_B) as repos:
            foreign = repos.municipal.get_project(CODE)

        assert found == MunicipalProject(project, CODE, STUDY_A, 4)
        assert foreign is None

    def test_adds_one_procedure_per_project_and_reads_it_back(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)
        with backend.unit(STUDY_A) as repos:
            assert repos.municipal.get(project) is None

        added = present(backend, project)
        with backend.unit(STUDY_A) as repos:
            read = repos.municipal.get(project, lock=True)

        assert added.id and added.project_id == project
        assert read == added
        assert (read.status, read.presented_on, read.version) == (
            MunicipalStatus.PRESENTED,
            PRESENTED,
            1,
        )
        with pytest.raises(backend.refused):
            present(backend, project)

    def test_a_project_of_another_study_is_not_found(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)

        with pytest.raises(ProjectNotFound):
            present(backend, project, study_id=STUDY_B)
        present(backend, project)
        with backend.unit(STUDY_B) as repos:
            assert repos.municipal.get(project) is None

    def test_saves_status_license_and_version_but_not_the_presentation(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)
        procedure = present(backend, project)

        granted = procedure.grant(["Fianza (sample)"], granted_on=date(2026, 12, 20))
        with backend.unit(STUDY_A) as repos:
            repos.municipal.save(replace(granted, presented_on=date(2026, 11, 1)))
        with backend.unit(STUDY_A) as repos:
            read = repos.municipal.get(project)

        assert read == granted


class TestRequirements:
    def test_adds_a_requirement_with_its_tasks_in_order(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)
        deliverable = add_deliverable(backend, project)
        procedure = present(backend, project)

        updated, first = require(procedure, deliverable)
        with backend.unit(STUDY_A) as repos:
            saved = repos.municipal.add_requirement(procedure.id, first)
            repos.municipal.save(updated.with_requirement(saved))
        with backend.unit(STUDY_A) as repos:
            read = repos.municipal.get(project)

        assert saved.id and all(task.id for task in saved.tasks)
        assert [t.description for t in saved.tasks] == ["Memoria (sample)", "Plano 3 (sample)"]
        assert replace(saved, id="", tasks=first.tasks) == first
        assert read.requirements == (saved,)
        assert (read.status, read.version) == (MunicipalStatus.REQUIREMENT, 2)

    def test_saves_tasks_and_the_corrected_requirement(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)
        deliverable = add_deliverable(backend, project)
        procedure = present(backend, project)
        updated, requirement = require(procedure, deliverable, tasks=("Memoria (sample)",))
        with backend.unit(STUDY_A) as repos:
            saved = repos.municipal.add_requirement(procedure.id, requirement)
        procedure = updated.with_requirement(saved)

        toggled, task = procedure.toggle_task(saved.id, saved.tasks[0].id, True)
        corrected = toggled.correct(saved.id, date(2026, 12, 18))
        with backend.unit(STUDY_A) as repos:
            repos.municipal.save_task(saved.id, task)
            repos.municipal.save_requirement(corrected.requirements[0])
            repos.municipal.save(corrected)
        with backend.unit(STUDY_A) as repos:
            read = repos.municipal.get(project)

        assert read == corrected
        assert read.requirements[0].status is RequirementStatus.CORRECTED
        assert read.requirements[0].tasks[0].done is True

    def test_a_requirement_needs_a_procedure_and_deliverables_of_its_study(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)
        foreign_project = backend.add_project(STUDY_B, OTHER, phase=4)
        foreign = add_deliverable(backend, foreign_project, study_id=STUDY_B)
        procedure = present(backend, project)

        with pytest.raises(ProcedureNotFound), backend.unit(STUDY_B) as repos:
            repos.municipal.add_requirement(procedure.id, require(procedure, foreign)[1])
        with pytest.raises(backend.refused), backend.unit(STUDY_A) as repos:
            repos.municipal.add_requirement(procedure.id, require(procedure, foreign)[1])
        with backend.unit(STUDY_A) as repos:
            assert repos.municipal.get(project).requirements == ()


class TestIssuedDeliverables:
    def test_finds_the_latest_issued_or_the_given_one(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)
        older = add_deliverable(backend, project)
        newer = add_deliverable(backend, project, at=ISSUED_AT + timedelta(days=2))
        draft = add_deliverable(backend, project, issued=False)

        with backend.unit(STUDY_A) as repos:
            latest = repos.municipal.get_issued_deliverable(project)
            given = repos.municipal.get_issued_deliverable(project, older)
            missing = [
                repos.municipal.get_issued_deliverable(project, value)
                for value in (draft, UNKNOWN, "deliverable-1")
            ]
        with backend.unit(STUDY_B) as repos:
            foreign = repos.municipal.get_issued_deliverable(project)

        assert latest == IssuedDeliverableRef(id=newer, version=1, phase=4)
        assert given == IssuedDeliverableRef(id=older, version=1, phase=4)
        assert missing == [None, None, None]
        assert foreign is None

    def test_opening_the_correction_moves_only_the_live_row_to_n_plus_1(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)
        deliverable = add_deliverable(backend, project)

        with backend.unit(STUDY_A) as repos:
            version = repos.municipal.open_correction(project, deliverable, USER, NOW)
        with backend.unit(STUDY_A) as repos:
            live = repos.deliverables.get(project, deliverable)
            issued = repos.municipal.get_issued_deliverable(project, deliverable)

        assert version == 2
        assert (live.status, live.version) == (DocumentStatus.CORRECTED, 2)
        assert issued is None
        with pytest.raises(IssuedDeliverableMissing), backend.unit(STUDY_A) as repos:
            repos.municipal.open_correction(project, deliverable, USER, NOW)

    def test_another_study_cannot_open_the_correction(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)
        deliverable = add_deliverable(backend, project)

        for target in (deliverable, UNKNOWN, "deliverable-1"):
            with pytest.raises(IssuedDeliverableMissing), backend.unit(STUDY_B) as repos:
                repos.municipal.open_correction(project, target, USER, NOW)
        with backend.unit(STUDY_A) as repos:
            assert repos.deliverables.get(project, deliverable).status is DocumentStatus.ISSUED


class TestPauses:
    def test_opens_closes_and_lists_the_pauses_newest_first(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)

        with backend.unit(STUDY_A) as repos:
            first = repos.pauses.add(a_pause(project))
            repos.pauses.set_paused(project, True)
            assert repos.pauses.get_open_pause(project) == first
        with backend.unit(STUDY_A) as repos:
            closed = repos.pauses.close(first.id, date(2026, 12, 10), USER)
            repos.pauses.set_paused(project, False)
            second = repos.pauses.add(a_pause(project, started_on=date(2026, 12, 18)))
        with backend.unit(STUDY_A) as repos:
            listed = repos.pauses.list_pauses(project)
            flag = repos.pauses.get_project(CODE).paused

        assert first.id and first.resumed_on is None and first.reason is PauseReason.AUTHORITY_WAIT
        assert (closed.resumed_on, closed.closed_by) == (date(2026, 12, 10), USER)
        assert listed == [second, closed]
        assert flag is False

    def test_a_project_has_one_open_pause_at_most(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)
        with backend.unit(STUDY_A) as repos:
            repos.pauses.add(a_pause(project, PauseReason.CLIENT_WAIT))

        with pytest.raises(backend.refused), backend.unit(STUDY_A) as repos:
            repos.pauses.add(a_pause(project))
        with backend.unit(STUDY_A) as repos:
            assert repos.pauses.get_open_pause(project).reason is PauseReason.CLIENT_WAIT

    def test_another_study_neither_sees_nor_opens_pauses(self, backend):
        project = backend.add_project(STUDY_A, CODE, phase=4)
        with backend.unit(STUDY_A) as repos:
            repos.pauses.add(a_pause(project))

        with backend.unit(STUDY_B) as repos:
            assert repos.pauses.get_open_pause(project) is None
            assert repos.pauses.list_pauses(project) == []
            assert repos.pauses.get_project(CODE) is None
        with pytest.raises(backend.refused), backend.unit(STUDY_B) as repos:
            repos.pauses.add(a_pause(project, study_id=STUDY_B))

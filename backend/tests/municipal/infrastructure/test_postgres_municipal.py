"""PostgresMunicipal (RGB-37) on real Postgres: migration 026, RLS and the adapter.

Names fixed here:
`backend.app.municipal.infrastructure.postgres_municipal.PostgresMunicipal(conn)` implementing
`MunicipalRepository`:
- `get_project(code, lock=False) -> MunicipalProject | None`;
- `get(project_id, lock=False) -> MunicipalProcedure | None` with requirements and tasks in
  creation order;
- `add(project_id, procedure) -> MunicipalProcedure` with the database id;
- `save(procedure)` updates status, license, grant date and version;
- `add_requirement(procedure_id, requirement) -> Requirement` with database ids for the
  requirement and its tasks;
- `save_requirement(requirement)` updates status, completion date and version;
- `save_task(requirement_id, task)` updates `done`;
- `get_issued_deliverable(project_id, deliverable_id=None) -> IssuedDeliverableRef | None`
  (only issued deliverables; an explicit id must be issued);
- `open_correction(project_id, deliverable_id, actor, at) -> int`: `ISSUED -> CORRECTED` with
  the existing documentary rule, version n+1 on the live row, issued copy untouched.
"""

import threading
import time
from dataclasses import replace
from datetime import date, datetime, timezone

import psycopg
import pytest
from backend.app.municipal.domain.errors import (
    IssuedDeliverableMissing,
    ProcedureNotFound,
    ProjectNotFound,
)
from backend.app.municipal.domain.ports import IssuedDeliverableRef, MunicipalProject
from backend.app.municipal.domain.procedure import (
    MunicipalProcedure,
    MunicipalStatus,
    Requirement,
    RequirementStatus,
    RequirementTask,
)
from backend.app.municipal.infrastructure.postgres_municipal import PostgresMunicipal
from backend.app.shared.db import study_transaction
from backend.app.study.domain.context import RequestContext, Role

pytestmark = pytest.mark.integration

STUDY_A = "11111111-1111-1111-1111-111111111111"
STUDY_B = "22222222-2222-2222-2222-222222222222"
CODE = "PRY-2026-001"
OTHER_CODE = "PRY-2026-002"
PRESENTED = date(2026, 12, 1)
TODAY = date(2026, 12, 16)
RECEIVED = date(2026, 12, 10)
DUE = date(2026, 12, 24)
NOW = datetime(2026, 12, 16, 15, 0, tzinfo=timezone.utc)
DESCRIPTION = "Falta el plano de emplazamiento firmado (sample)"
TASKS = ["Aportar plano de emplazamiento (sample)", "Revisar memoria (sample)"]
CONDITIONS = (
    "Ejecutar con paneles de fibrocemento (sample)",
    "Presentar plan de residuos (sample)",
)
LINK = "https://example.test/documents/basico"
NAME = "Proyecto básico (sample)"


def a_context(study_id=STUDY_A):
    return RequestContext(study_id=study_id, user_id="demo-user", role=Role.PROJECT_DIRECTOR)


@pytest.fixture
def url(schema_url):
    url, _ = schema_url
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute(
            "INSERT INTO studies (id, name) VALUES (%s, 'A (sample)'), (%s, 'B (sample)')",
            (STUDY_A, STUDY_B),
        )
        admin.execute(
            "INSERT INTO projects (study_id, code, name, current_phase) VALUES "
            "(%s, %s, 'House (sample)', 4), (%s, %s, 'Other house (sample)', 4), "
            "(%s, %s, 'Foreign house (sample)', 4)",
            (STUDY_A, CODE, STUDY_A, OTHER_CODE, STUDY_B, OTHER_CODE),
        )
    return url


def rows(url, sql, params=()):
    with psycopg.connect(url, autocommit=True) as admin:
        cursor = admin.execute(sql, params)
        return cursor.fetchall() if cursor.description else []


def project_id(url, code=CODE, study_id=STUDY_A):
    ((found,),) = rows(
        url,
        "SELECT id::text FROM projects WHERE study_id = %s AND code = %s",
        (study_id, code),
    )
    return found


def run(url, action, study_id=STUDY_A):
    with study_transaction(url, a_context(study_id)) as conn:
        return action(PostgresMunicipal(conn))


def add_procedure(url, code=CODE, study_id=STUDY_A, presented_on=PRESENTED):
    target = project_id(url, code, study_id)
    return run(
        url,
        lambda repo: repo.add(
            target, MunicipalProcedure.present(project_id=target, presented_on=presented_on)
        ),
        study_id,
    )


def a_requirement(deliverable_id, *, version=1, **changes):
    requirement = Requirement(
        id="",
        description=DESCRIPTION,
        received_on=RECEIVED,
        due_on=DUE,
        status=RequirementStatus.OPEN,
        completed_on=None,
        issued_deliverable_id=deliverable_id,
        issued_version=version,
        correction_deliverable_id=deliverable_id,
        correction_version=version + 1,
        tasks=tuple(RequirementTask(id="", description=text) for text in TASKS),
        version=1,
    )
    return replace(requirement, **changes)


def add_deliverable(
    url,
    *,
    code=CODE,
    study_id=STUDY_A,
    status="issued",
    version=1,
    name=NAME,
    created_at=None,
):
    signatory = "demo-user" if status == "issued" else None
    issued_at = NOW if status == "issued" else None
    with psycopg.connect(url, autocommit=True) as admin:
        (deliverable_id,) = admin.execute(
            "INSERT INTO deliverables (study_id, project_id, name, phase, status, version, "
            "author, signatory, issued_at, folder_link) "
            "SELECT study_id, id, %s, 4, %s, %s, 'demo-user', %s, %s, %s FROM projects "
            "WHERE study_id = %s AND code = %s RETURNING id::text",
            (name, status, version, signatory, issued_at, LINK, study_id, code),
        ).fetchone()
        if status == "issued":
            admin.execute(
                "INSERT INTO deliverable_versions (study_id, deliverable_id, project_id, "
                "version, name, phase, status, author, signatory, issued_at, folder_link, "
                "frozen_by) SELECT study_id, id, project_id, version, name, phase, status, "
                "author, signatory, issued_at, folder_link, 'demo-user' FROM deliverables "
                "WHERE id = %s::uuid",
                (deliverable_id,),
            )
        if created_at is not None:
            admin.execute(
                "UPDATE deliverables SET created_at = %s WHERE id = %s::uuid",
                (created_at, deliverable_id),
            )
    return deliverable_id


class TestProject:
    def test_returns_id_code_study_and_phase(self, url):
        assert run(url, lambda repo: repo.get_project(CODE)) == MunicipalProject(
            project_id(url), CODE, STUDY_A, 4
        )

    def test_unknown_code(self, url):
        assert run(url, lambda repo: repo.get_project("PRY-2026-999")) is None

    def test_another_study_does_not_see_it(self, url):
        assert run(url, lambda repo: repo.get_project(CODE), study_id=STUDY_B) is None

    def test_lock_serializes_concurrent_writers(self, url):
        order = []
        holding = threading.Event()

        def first():
            with study_transaction(url, a_context()) as conn:
                PostgresMunicipal(conn).get_project(CODE, lock=True)
                holding.set()
                time.sleep(0.5)
                order.append("first commits")

        def second():
            holding.wait()
            with study_transaction(url, a_context()) as conn:
                PostgresMunicipal(conn).get_project(CODE, lock=True)
                order.append("second locked")

        threads = [threading.Thread(target=first), threading.Thread(target=second)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        assert order == ["first commits", "second locked"]


class TestProcedures:
    def test_add_returns_the_database_id_and_get_round_trips(self, url):
        target = project_id(url)
        saved = add_procedure(url)

        assert saved.id
        assert saved.project_id == target
        assert run(url, lambda repo: repo.get(target)) == saved

    def test_add_unknown_project_raises(self, url):
        with pytest.raises(ProjectNotFound):
            run(
                url,
                lambda repo: repo.add(
                    "00000000-0000-0000-0000-000000000000",
                    MunicipalProcedure.present(project_id="x", presented_on=PRESENTED),
                ),
            )

    def test_only_one_procedure_per_project(self, url):
        add_procedure(url)

        with pytest.raises(psycopg.errors.UniqueViolation):
            add_procedure(url)

    def test_save_updates_status_license_version_and_timestamp(self, url):
        saved = add_procedure(url)
        ((created,),) = rows(
            url, "SELECT updated_at FROM municipal_procedures WHERE id = %s::uuid", (saved.id,)
        )
        time.sleep(0.05)
        granted = replace(
            saved,
            status=MunicipalStatus.GRANTED,
            granted_on=TODAY,
            license_conditions=CONDITIONS,
            version=3,
        )

        run(url, lambda repo: repo.save(granted))

        assert run(url, lambda repo: repo.get(project_id(url))) == granted
        ((updated,),) = rows(
            url, "SELECT updated_at FROM municipal_procedures WHERE id = %s::uuid", (saved.id,)
        )
        assert updated > created

    def test_add_requirement_assigns_ids_and_persists_fields_and_tasks(self, url):
        procedure = add_procedure(url)
        deliverable_id = add_deliverable(url, version=2)

        saved = run(
            url,
            lambda repo: repo.add_requirement(
                procedure.id, a_requirement(deliverable_id, version=2)
            ),
        )

        assert saved.id
        assert [task.id for task in saved.tasks] and all(task.id for task in saved.tasks)
        assert [task.description for task in saved.tasks] == TASKS
        assert [task.done for task in saved.tasks] == [False, False]
        expected = replace(
            saved,
            id="",
            tasks=tuple(replace(task, id="") for task in saved.tasks),
        )
        assert expected == a_requirement(deliverable_id, version=2)
        assert run(url, lambda repo: repo.get(project_id(url))) == replace(
            procedure, requirements=(saved,)
        )
        assert rows(
            url,
            "SELECT position, done FROM municipal_requirement_tasks "
            "WHERE requirement_id = %s::uuid ORDER BY position, id",
            (saved.id,),
        ) == [(1, False), (2, False)]

    def test_requirements_and_their_tasks_keep_creation_order(self, url):
        procedure = add_procedure(url)
        deliverable_id = add_deliverable(url)
        first = run(
            url, lambda repo: repo.add_requirement(procedure.id, a_requirement(deliverable_id))
        )
        second = run(
            url,
            lambda repo: repo.add_requirement(
                procedure.id,
                a_requirement(deliverable_id, description="Falta la memoria (sample)", tasks=[]),
            ),
        )

        read = run(url, lambda repo: repo.get(project_id(url)))

        assert [requirement.id for requirement in read.requirements] == [first.id, second.id]
        assert [task.description for task in read.requirements[0].tasks] == TASKS
        assert rows(
            url,
            "SELECT position FROM municipal_requirements ORDER BY position, id",
        ) == [(1,), (2,)]

    def test_add_requirement_without_procedure_raises(self, url):
        deliverable_id = add_deliverable(url)

        with pytest.raises(ProcedureNotFound):
            run(
                url,
                lambda repo: repo.add_requirement(
                    "00000000-0000-0000-0000-000000000000",
                    a_requirement(deliverable_id),
                ),
            )

    def test_save_requirement_updates_status_completion_and_version(self, url):
        procedure = add_procedure(url)
        deliverable_id = add_deliverable(url)
        saved = run(
            url, lambda repo: repo.add_requirement(procedure.id, a_requirement(deliverable_id))
        )
        corrected = replace(
            saved,
            status=RequirementStatus.CORRECTED,
            completed_on=TODAY,
            version=2,
        )

        run(url, lambda repo: repo.save_requirement(corrected))

        assert run(url, lambda repo: repo.get(project_id(url))).requirements == (corrected,)

    def test_save_task_updates_the_done_flag(self, url):
        procedure = add_procedure(url)
        deliverable_id = add_deliverable(url)
        saved = run(
            url, lambda repo: repo.add_requirement(procedure.id, a_requirement(deliverable_id))
        )
        target = replace(saved.tasks[1], done=True)

        run(url, lambda repo: repo.save_task(saved.id, target))

        read = run(url, lambda repo: repo.get(project_id(url)))
        assert [task.done for task in read.requirements[0].tasks] == [False, True]

    def test_another_study_neither_reads_nor_writes_the_procedure(self, url):
        procedure = add_procedure(url)
        deliverable_id = add_deliverable(url)
        requirement = run(
            url, lambda repo: repo.add_requirement(procedure.id, a_requirement(deliverable_id))
        )
        target = project_id(url)

        with study_transaction(url, a_context(STUDY_B)) as conn:
            repo = PostgresMunicipal(conn)
            assert repo.get(target) is None
            with pytest.raises(ProjectNotFound):
                repo.add(target, MunicipalProcedure.present(project_id=target, presented_on=DUE))
            repo.save(
                replace(
                    procedure,
                    status=MunicipalStatus.GRANTED,
                    granted_on=TODAY,
                    license_conditions=CONDITIONS,
                    version=9,
                )
            )
            with pytest.raises(ProcedureNotFound):
                repo.add_requirement(procedure.id, a_requirement(deliverable_id))
            repo.save_requirement(
                replace(
                    requirement, status=RequirementStatus.CORRECTED, completed_on=TODAY, version=9
                )
            )
            repo.save_task(requirement.id, replace(requirement.tasks[0], done=True))

        assert run(url, lambda repo: repo.get(target)) == replace(
            procedure, requirements=(requirement,)
        )
        assert requirement.tasks[0].done is False


class TestDeliverables:
    def test_the_latest_issued_deliverable_is_used_when_no_id_is_given(self, url):
        target = project_id(url)
        add_deliverable(url, status="draft", created_at=datetime(2026, 12, 20, tzinfo=timezone.utc))
        old = add_deliverable(url, version=1, created_at=datetime(2026, 12, 1, tzinfo=timezone.utc))
        new = add_deliverable(
            url, version=2, created_at=datetime(2026, 12, 10, tzinfo=timezone.utc)
        )

        found = run(url, lambda repo: repo.get_issued_deliverable(target))

        assert found == IssuedDeliverableRef(id=new, version=2, phase=4)
        assert old != new

    def test_an_explicit_id_must_be_an_issued_deliverable_of_the_project(self, url):
        target = project_id(url)
        issued = add_deliverable(url, version=3)
        draft = add_deliverable(url, status="draft")
        other_project = add_deliverable(url, code=OTHER_CODE)
        foreign = add_deliverable(url, study_id=STUDY_B, code=OTHER_CODE)

        assert run(url, lambda repo: repo.get_issued_deliverable(target, issued)) == (
            IssuedDeliverableRef(id=issued, version=3, phase=4)
        )
        for missing in (
            draft,
            other_project,
            foreign,
            "00000000-0000-0000-0000-000000000000",
            "deliverable-1",
        ):
            assert (
                run(url, lambda repo, missing=missing: repo.get_issued_deliverable(target, missing))
                is None
            )

    def test_an_issued_deliverable_of_another_study_is_not_visible(self, url):
        foreign = add_deliverable(url, study_id=STUDY_B, code=OTHER_CODE)
        foreign_project = project_id(url, OTHER_CODE, STUDY_B)

        assert run(url, lambda repo: repo.get_issued_deliverable(foreign_project)) is None
        assert (
            run(url, lambda repo: repo.get_issued_deliverable(foreign_project), study_id=STUDY_A)
            is None
        )
        assert run(url, lambda repo: repo.get_issued_deliverable(project_id(url), foreign)) is None

    def test_open_correction_moves_the_live_document_to_version_n_plus_1(self, url):
        target = project_id(url)
        deliverable_id = add_deliverable(url, version=1)

        new_version = run(
            url,
            lambda repo: repo.open_correction(target, deliverable_id, "demo-user", NOW),
        )

        assert new_version == 2
        assert rows(
            url,
            "SELECT status, version, reviewer, approver, signatory, issued_at, name, "
            "folder_link FROM deliverables WHERE id = %s::uuid",
            (deliverable_id,),
        ) == [("corrected", 2, None, None, None, None, NAME, LINK)]
        assert rows(
            url,
            "SELECT version, status, signatory, issued_at, frozen_by FROM deliverable_versions "
            "WHERE deliverable_id = %s::uuid ORDER BY version",
            (deliverable_id,),
        ) == [(1, "issued", "demo-user", NOW, "demo-user")]
        assert run(url, lambda repo: repo.get_issued_deliverable(target)) is None

    @pytest.mark.parametrize("status", ["draft", "in_review", "approved", "corrected", "final"])
    def test_only_an_issued_deliverable_is_corrected(self, url, status):
        deliverable_id = add_deliverable(url, status=status)

        with pytest.raises(IssuedDeliverableMissing):
            run(
                url,
                lambda repo: repo.open_correction(
                    project_id(url), deliverable_id, "demo-user", NOW
                ),
            )

        assert rows(
            url,
            "SELECT status, version FROM deliverables WHERE id = %s::uuid",
            (deliverable_id,),
        ) == [(status, 1)]

    def test_open_correction_rejects_missing_or_foreign_deliverables(self, url):
        deliverable_id = add_deliverable(url)
        other_project = project_id(url, OTHER_CODE)
        foreign_project = project_id(url, OTHER_CODE, STUDY_B)

        for target, candidate, study_id in (
            (project_id(url), "00000000-0000-0000-0000-000000000000", STUDY_A),
            (project_id(url), "deliverable-1", STUDY_A),
            (other_project, deliverable_id, STUDY_A),
            (project_id(url), deliverable_id, STUDY_B),
        ):
            with pytest.raises(IssuedDeliverableMissing):
                run(
                    url,
                    lambda repo, target=target, candidate=candidate: repo.open_correction(
                        target, candidate, "demo-user", NOW
                    ),
                    study_id=study_id,
                )

        assert rows(
            url,
            "SELECT status, version FROM deliverables WHERE id = %s::uuid",
            (deliverable_id,),
        ) == [("issued", 1)]
        assert foreign_project != other_project

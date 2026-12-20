"""Domain rules of the municipal procedure (RGB-37): states, deadlines, tasks, correction link,
license conditions and permissions. Pure Python, no database or web framework."""

from dataclasses import replace
from datetime import date

import pytest
from backend.app.municipal.domain.errors import (
    InvalidField,
    InvalidTransition,
    PendingTasks,
    RequirementNotFound,
    TaskNotFound,
)
from backend.app.municipal.domain.procedure import (
    MunicipalProcedure,
    MunicipalStatus,
    RequirementStatus,
    allowed_actions,
    permissions_for,
)

TODAY = date(2026, 12, 16)
RECEIVED = date(2026, 12, 10)
DUE = date(2026, 12, 24)
DESCRIPTION = "Falta el plano de emplazamiento firmado (sample)"
TASKS = ["Aportar plano de emplazamiento (sample)", "Revisar memoria (sample)"]
CONDITIONS = [
    "Ejecutar con paneles de fibrocemento (sample)",
    "Presentar plan de residuos (sample)",
]


def a_procedure(status=MunicipalStatus.PRESENTED, **changes):
    procedure = MunicipalProcedure(
        id="procedure-1",
        project_id="project-1",
        status=status,
        presented_on=date(2026, 12, 1),
        granted_on=None,
        license_conditions=(),
        requirements=(),
        version=1,
    )
    return replace(procedure, **changes)


def a_requirement(description=DESCRIPTION, done=False, **changes):
    requirement = replace(
        a_procedure().register_requirement(
            description=description,
            received_on=RECEIVED,
            due_on=DUE,
            tasks=TASKS,
            issued_deliverable_id="deliverable-1",
            issued_version=2,
            correction_deliverable_id="deliverable-1",
            correction_version=3,
            now=TODAY,
        )[1]
    )
    if done:
        requirement = replace(
            requirement,
            tasks=tuple(replace(task, done=True) for task in requirement.tasks),
        )
    return replace(requirement, id="requirement-1", **changes)


class TestPresent:
    def test_a_new_procedure_is_presented_at_version_1(self):
        procedure = MunicipalProcedure.present(project_id="project-1", presented_on=TODAY)

        assert procedure.id == ""
        assert procedure.project_id == "project-1"
        assert procedure.status is MunicipalStatus.PRESENTED
        assert (procedure.presented_on, procedure.version) == (TODAY, 1)
        assert (procedure.granted_on, procedure.license_conditions) == (None, ())
        assert procedure.requirements == ()


class TestRequirement:
    @pytest.mark.parametrize("status", [MunicipalStatus.PRESENTED, MunicipalStatus.CORRECTED])
    def test_registers_a_requirement_from_presented_or_corrected(self, status):
        procedure = a_procedure(status)

        updated, requirement = procedure.register_requirement(
            description=f"  {DESCRIPTION}  ",
            received_on=RECEIVED,
            due_on=DUE,
            tasks=[f" {task} " for task in TASKS],
            issued_deliverable_id="deliverable-1",
            issued_version=2,
            correction_deliverable_id="deliverable-1",
            correction_version=3,
            now=TODAY,
        )

        assert updated.status is MunicipalStatus.REQUIREMENT
        assert updated.version == procedure.version + 1
        assert updated.requirements == (requirement,)
        assert requirement.id == ""
        assert (requirement.description, requirement.received_on, requirement.due_on) == (
            DESCRIPTION,
            RECEIVED,
            DUE,
        )
        assert requirement.status is RequirementStatus.OPEN
        assert requirement.completed_on is None
        assert (
            requirement.issued_deliverable_id,
            requirement.issued_version,
            requirement.correction_deliverable_id,
            requirement.correction_version,
        ) == ("deliverable-1", 2, "deliverable-1", 3)
        assert [t.description for t in requirement.tasks] == TASKS
        assert all(not t.done for t in requirement.tasks)

    @pytest.mark.parametrize("status", [MunicipalStatus.REQUIREMENT, MunicipalStatus.GRANTED])
    def test_rejects_a_requirement_outside_presented_or_corrected(self, status):
        with pytest.raises(InvalidTransition) as error:
            a_procedure(status).register_requirement(
                description=DESCRIPTION,
                received_on=RECEIVED,
                due_on=DUE,
                tasks=TASKS,
                issued_deliverable_id="deliverable-1",
                issued_version=1,
                correction_deliverable_id="deliverable-1",
                correction_version=2,
                now=TODAY,
            )
        assert error.value.code == "invalid_transition"
        assert error.value.details() == {"status": status.value, "action": "require"}

    @pytest.mark.parametrize("description", ["", "   ", "x" * 2001])
    def test_description_is_required_and_bounded(self, description):
        with pytest.raises(InvalidField) as error:
            a_procedure().register_requirement(
                description=description,
                received_on=RECEIVED,
                due_on=DUE,
                tasks=TASKS,
                issued_deliverable_id="d",
                issued_version=1,
                correction_deliverable_id="d",
                correction_version=2,
                now=TODAY,
            )
        assert error.value.field == "description"

    def test_due_date_cannot_be_before_receipt(self):
        with pytest.raises(InvalidField) as error:
            a_procedure().register_requirement(
                description=DESCRIPTION,
                received_on=DUE,
                due_on=RECEIVED,
                tasks=TASKS,
                issued_deliverable_id="d",
                issued_version=1,
                correction_deliverable_id="d",
                correction_version=2,
                now=TODAY,
            )
        assert error.value.field == "due_on"

    @pytest.mark.parametrize("tasks", [[], "una tarea", ["ok", "  "], ["x" * 501]])
    def test_tasks_are_a_non_empty_list_of_bounded_texts(self, tasks):
        with pytest.raises(InvalidField) as error:
            a_procedure().register_requirement(
                description=DESCRIPTION,
                received_on=RECEIVED,
                due_on=DUE,
                tasks=tasks,
                issued_deliverable_id="d",
                issued_version=1,
                correction_deliverable_id="d",
                correction_version=2,
                now=TODAY,
            )
        assert error.value.field == "tasks"

    @pytest.mark.parametrize("field", ["received_on", "due_on"])
    def test_dates_must_be_iso(self, field):
        data = {
            "received_on": RECEIVED,
            "due_on": DUE,
            "description": DESCRIPTION,
            "tasks": TASKS,
            "issued_deliverable_id": "d",
            "issued_version": 1,
            "correction_deliverable_id": "d",
            "correction_version": 2,
            "now": TODAY,
        }
        data[field] = "2026-13-40"
        with pytest.raises(InvalidField) as error:
            a_procedure().register_requirement(**data)
        assert error.value.field == field


class TestTasksAndCorrection:
    def test_toggles_a_task_and_bumps_the_version(self):
        procedure = a_procedure(MunicipalStatus.REQUIREMENT)
        procedure, requirement = _with_requirement(procedure)

        updated, task = procedure.toggle_task(requirement.id, requirement.tasks[0].id, True)

        assert updated.version == procedure.version + 1
        assert updated.requirements[0].tasks[0].done is True
        assert task.done is True
        assert updated.requirements[0].tasks[1].done is False

    def test_toggle_requires_requirement_state(self):
        with pytest.raises(InvalidTransition):
            a_procedure(MunicipalStatus.PRESENTED).toggle_task("r", "t", True)

    def test_unknown_requirement_or_task_is_not_found(self):
        procedure, requirement = _with_requirement(a_procedure(MunicipalStatus.REQUIREMENT))
        with pytest.raises(RequirementNotFound):
            procedure.toggle_task("other", requirement.tasks[0].id, True)
        with pytest.raises(TaskNotFound):
            procedure.toggle_task(requirement.id, "other", True)

    def test_correction_requires_all_tasks_done(self):
        procedure, requirement = _with_requirement(a_procedure(MunicipalStatus.REQUIREMENT))
        with pytest.raises(PendingTasks) as error:
            procedure.correct(requirement.id, TODAY)
        assert error.value.code == "pending_tasks"

    def test_correction_marks_requirement_and_procedure_as_corrected(self):
        procedure, requirement = _with_requirement(a_procedure(MunicipalStatus.REQUIREMENT))
        for task in requirement.tasks:
            procedure, _ = procedure.toggle_task(requirement.id, task.id, True)

        updated = procedure.correct(requirement.id, TODAY)

        assert updated.status is MunicipalStatus.CORRECTED
        assert updated.version == procedure.version + 1
        assert updated.requirements[0].status is RequirementStatus.CORRECTED
        assert updated.requirements[0].completed_on == TODAY

    def test_correction_requires_requirement_state(self):
        with pytest.raises(InvalidTransition):
            a_procedure(MunicipalStatus.PRESENTED).correct("r", TODAY)

    def test_a_second_requirement_can_follow_a_corrected_one(self):
        procedure = a_procedure(MunicipalStatus.CORRECTED)
        procedure, first = _with_requirement(procedure, status=RequirementStatus.CORRECTED)
        procedure = replace(
            procedure,
            status=MunicipalStatus.CORRECTED,
            requirements=(first,),
        )

        updated, second = procedure.register_requirement(
            description="Falta la memoria de residuos (sample)",
            received_on=RECEIVED,
            due_on=DUE,
            tasks=["Aportar memoria (sample)"],
            issued_deliverable_id="deliverable-1",
            issued_version=3,
            correction_deliverable_id="deliverable-1",
            correction_version=4,
            now=TODAY,
        )

        assert updated.status is MunicipalStatus.REQUIREMENT
        assert [r.description for r in updated.requirements] == [DESCRIPTION, second.description]


class TestGrant:
    @pytest.mark.parametrize("status", [MunicipalStatus.PRESENTED, MunicipalStatus.CORRECTED])
    def test_grants_a_license_with_conditions(self, status):
        procedure = a_procedure(status)

        updated = procedure.grant([f" {c} " for c in CONDITIONS], granted_on=TODAY)

        assert updated.status is MunicipalStatus.GRANTED
        assert updated.granted_on == TODAY
        assert updated.license_conditions == tuple(CONDITIONS)
        assert updated.version == procedure.version + 1

    @pytest.mark.parametrize("status", [MunicipalStatus.REQUIREMENT, MunicipalStatus.GRANTED])
    def test_cannot_grant_from_requirement_or_granted(self, status):
        with pytest.raises(InvalidTransition) as error:
            a_procedure(status).grant(CONDITIONS, granted_on=TODAY)
        assert error.value.action == "grant"

    @pytest.mark.parametrize("conditions", [[], "una condición", ["ok", "  "], ["x" * 1001]])
    def test_conditions_are_a_non_empty_list_of_bounded_texts(self, conditions):
        with pytest.raises(InvalidField) as error:
            a_procedure().grant(conditions, granted_on=TODAY)
        assert error.value.field == "conditions"


class TestPermissions:
    @pytest.mark.parametrize(
        ("status", "actions"),
        [
            (MunicipalStatus.PRESENTED, ("require", "grant")),
            (MunicipalStatus.REQUIREMENT, ("correct", "toggle_task")),
            (MunicipalStatus.CORRECTED, ("require", "grant")),
            (MunicipalStatus.GRANTED, ()),
        ],
    )
    def test_actions_for_each_status(self, status, actions):
        assert allowed_actions(status) == actions
        assert permissions_for(a_procedure(status), can_edit_project=True).actions == actions

    def test_without_edit_permission_only_reads(self):
        permissions = permissions_for(a_procedure(), can_edit_project=False)
        assert permissions.can_edit_project is False
        assert permissions.actions == ()


def _with_requirement(procedure, status=RequirementStatus.OPEN):
    base = replace(procedure, status=MunicipalStatus.PRESENTED, requirements=())
    updated, requirement = base.register_requirement(
        description=DESCRIPTION,
        received_on=RECEIVED,
        due_on=DUE,
        tasks=TASKS,
        issued_deliverable_id="deliverable-1",
        issued_version=2,
        correction_deliverable_id="deliverable-1",
        correction_version=3,
        now=TODAY,
    )
    tasks = tuple(
        replace(task, id=f"task-{index}") for index, task in enumerate(requirement.tasks, start=1)
    )
    requirement = replace(requirement, id="requirement-1", tasks=tasks, status=status)
    updated = replace(
        updated,
        status=MunicipalStatus.REQUIREMENT
        if status is RequirementStatus.OPEN
        else MunicipalStatus.CORRECTED,
        requirements=(requirement,),
    )
    return updated, requirement

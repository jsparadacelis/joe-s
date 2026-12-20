"""RGB-37 municipal procedure routes over the in-memory repositories: presentation, requirement,
tasks, correction and license, with the authority wait pauses, the correction deliverable, the
permissions by role (AUTH_MODE=dev), validation errors and the audit trail of rejections.

A whole procedure end to end against Postgres and RLS between studies stay in
`test_municipal_routes_postgres.py`.
"""

from datetime import date, datetime, timedelta, timezone

import pytest

from backend.app.deliverables.domain.deliverable import Deliverable, DocumentStatus, Transition
from backend.app.shared.clock import studio_today
from backend.app.timing.domain.pause import NewPause
from backend.app.timing.domain.time_tracking import PauseReason
from backend.tests.support.fake_app import STUDY_A, STUDY_B, USER, fake_client
from backend.tests.support.fake_documents import FakeDeliverables
from backend.tests.support.fake_municipal import FakePauses
from backend.tests.support.in_memory import FakeDatabase

CODE = "PRY-2026-001"
MUNICIPAL = f"/api/projects/{CODE}/municipal"
REQUIREMENTS = f"{MUNICIPAL}/requirements"
LINK = "https://drive.example.test/folders/sample"
ISSUED_AT = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)
TODAY = studio_today()
EXPECTED = (TODAY + timedelta(days=30)).isoformat()
TASKS = ["Completar la memoria (sample)", "Corregir el plano 3 (sample)"]
EDITORS = [
    "Socio",
    "Director",
    "Director de proyecto",
    "Líder técnico",
    "Arquitecto",
    "Colaborador de obra",
]


@pytest.fixture
def db():
    database = FakeDatabase()
    database.add_study(STUDY_A, "A (sample)")
    database.add_study(STUDY_B, "B (sample)")
    database.add_project(STUDY_A, CODE, phase=4, name="House (sample)")
    return database


def project_id(db):
    return db.project_by_code(STUDY_A, CODE).id


def add_deliverable(db, *, issued=True, study_id=STUDY_A, code=CODE):
    deliverable = Deliverable.create(
        project_id="", name="Proyecto básico (sample)", folder_link=LINK, phase=4, author=USER
    )
    if issued:
        for transition in (Transition.SUBMIT, Transition.APPROVE, Transition.ISSUE):
            deliverable = deliverable.transition(transition, actor="signer", at=ISSUED_AT)
    project = db.project_by_code(study_id, code)
    return FakeDeliverables(db, study_id).add(project.id, deliverable).id


@pytest.fixture
def issued(db):
    return add_deliverable(db)


@pytest.fixture
def client_for(db):
    def make(study_id=STUDY_A, role="project_director"):
        return fake_client(db, dev_study_id=study_id, dev_role=role, dev_user_id=USER)

    return make


def audit_trail(db, entity="municipal_procedure"):
    return [(e.action, e.outcome.value) for e in db.audit_events if e.entity == entity]


def a_requirement(**changes):
    return {
        "description": "Falta justificar la accesibilidad (sample)",
        "received_on": "2026-12-10",
        "due_on": "2027-01-10",
        "tasks": TASKS,
        **changes,
    }


def pauses_of(db):
    return [
        (pause.reason.value, pause.resumed_on is None)
        for pause in FakePauses(db, STUDY_A).list_pauses(project_id(db))
    ][::-1]


def present(client):
    return client.post(MUNICIPAL, json={"expected_resumption": EXPECTED})


def require(client, **changes):
    return client.post(REQUIREMENTS, json=a_requirement(**changes))


def toggle(client, requirement, task, done=True):
    return client.patch(
        f"{REQUIREMENTS}/{requirement['id']}/tasks/{task['id']}", json={"done": done}
    )


def correct(client, requirement):
    return client.post(
        f"{REQUIREMENTS}/{requirement['id']}/correct", json={"expected_resumption": EXPECTED}
    )


def all_done(client, requirement):
    for task in requirement["tasks"]:
        response = toggle(client, requirement, task)
        assert response.status_code == 200
    return response.json()


class TestRead:
    def test_without_procedure_an_editor_may_present(self, client_for):
        response = client_for().get(MUNICIPAL)

        assert response.status_code == 200
        assert response.json() == {"procedure": None, "can_present": True}

    def test_a_reader_may_not_present(self, client_for):
        response = client_for(role="administration").get(MUNICIPAL)

        assert response.json() == {"procedure": None, "can_present": False}

    def test_outside_phase_four_nobody_may_present(self, db, client_for):
        db.project_by_code(STUDY_A, CODE).current_phase = 3

        assert client_for().get(MUNICIPAL).json() == {"procedure": None, "can_present": False}

    def test_an_unknown_project_is_404(self, client_for):
        response = client_for().get("/api/projects/PRY-0000-000/municipal")

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "project_not_found"

    def test_another_study_does_not_see_the_project(self, client_for):
        response = client_for(study_id=STUDY_B).get(MUNICIPAL)

        assert response.status_code == 404

    def test_a_reader_sees_the_procedure_without_actions(self, client_for):
        present(client_for())

        body = client_for(role="administration").get(MUNICIPAL).json()

        assert body["can_present"] is False
        assert body["procedure"]["status"] == "presented"
        assert body["procedure"]["permissions"] == {"can_edit_project": False, "actions": []}


class TestPresent:
    def test_presenting_opens_the_authority_wait_and_is_audited(self, db, client_for):
        response = present(client_for())

        assert response.status_code == 201
        body = response.json()
        assert body == {
            "id": body["id"],
            "status": "presented",
            "presented_on": TODAY.isoformat(),
            "granted_on": None,
            "license_conditions": [],
            "version": 1,
            "requirements": [],
            "expected_answer": EXPECTED,
            "permissions": {"can_edit_project": True, "actions": ["require", "grant"]},
        }
        assert pauses_of(db) == [("authority_wait", True)]
        assert db.project_by_code(STUDY_A, CODE).paused is True
        assert audit_trail(db) == [("present", "ok")]
        assert client_for().get(MUNICIPAL).json() == {"procedure": body, "can_present": False}

    def test_presenting_twice_is_409_and_audited(self, db, client_for):
        present(client_for())

        response = present(client_for())

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "already_presented"
        assert audit_trail(db) == [("present", "ok"), ("present", "rejected")]

    def test_outside_phase_four_is_409(self, db, client_for):
        db.project_by_code(STUDY_A, CODE).current_phase = 3

        response = present(client_for())

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "not_in_phase_four"
        assert db.municipal_procedures == {}
        assert audit_trail(db) == [("present", "rejected")]

    @pytest.mark.parametrize(
        "body",
        [
            {},
            {"expected_resumption": ""},
            {"expected_resumption": "10/01/2027"},
            {"expected_resumption": (TODAY - timedelta(days=1)).isoformat()},
        ],
    )
    def test_the_expected_resumption_is_required_from_today(self, db, client_for, body):
        response = client_for().post(MUNICIPAL, json=body)

        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "invalid_field"
        assert response.json()["detail"]["field"] == "expected_resumption"
        assert db.municipal_procedures == {}
        assert audit_trail(db) == [("present", "rejected")]

    def test_another_open_pause_blocks_the_presentation(self, db, client_for):
        FakePauses(db, STUDY_A).add(
            NewPause(
                study_id=STUDY_A,
                project_id=project_id(db),
                phase=4,
                reason=PauseReason.CLIENT_WAIT,
                started_on=TODAY,
                expected_resumption=TODAY + timedelta(days=7),
                opened_by="someone",
            )
        )

        response = present(client_for())

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "project_paused"
        assert pauses_of(db) == [("client_wait", True)]

    def test_only_the_editing_team_presents(self, db, client_for):
        response = present(client_for(role="administration"))

        assert response.status_code == 403
        assert response.json()["detail"]["code"] == "forbidden"
        assert response.json()["detail"]["allowed"] == EDITORS
        assert db.municipal_procedures == {}
        assert audit_trail(db) == [("present", "rejected")]
        assert db.audit_events[0].entity_id == CODE


class TestRequirement:
    def test_a_requirement_opens_the_correction_and_closes_the_wait(self, db, client_for, issued):
        editor = client_for()
        present(editor)

        response = require(editor)

        assert response.status_code == 201
        body = response.json()
        assert (body["status"], body["version"]) == ("requirement", 2)
        assert body["expected_answer"] is None
        assert body["permissions"]["actions"] == ["correct", "toggle_task"]
        (requirement,) = body["requirements"]
        assert requirement == {
            "id": requirement["id"],
            "description": "Falta justificar la accesibilidad (sample)",
            "received_on": "2026-12-10",
            "due_on": "2027-01-10",
            "status": "open",
            "completed_on": None,
            "issued_deliverable_id": issued,
            "issued_version": 1,
            "correction_deliverable_id": issued,
            "correction_version": 2,
            "tasks": [
                {"id": requirement["tasks"][0]["id"], "description": TASKS[0], "done": False},
                {"id": requirement["tasks"][1]["id"], "description": TASKS[1], "done": False},
            ],
        }
        corrected = db.deliverables[issued]
        assert (corrected.status, corrected.version) == (DocumentStatus.CORRECTED, 2)
        assert pauses_of(db) == [("authority_wait", False)]
        assert db.project_by_code(STUDY_A, CODE).paused is False
        assert audit_trail(db) == [("present", "ok"), ("require", "ok")]
        assert audit_trail(db, "deliverable") == [("correct", "ok")]

    def test_the_given_issued_deliverable_is_used(self, db, client_for, issued):
        other = add_deliverable(db)
        editor = client_for()
        present(editor)

        body = require(editor, deliverable_id=other).json()

        assert body["requirements"][0]["issued_deliverable_id"] == other
        assert db.deliverables[issued].status is DocumentStatus.ISSUED

    def test_without_an_issued_deliverable_is_409_and_audited(self, db, client_for):
        draft = add_deliverable(db, issued=False)
        editor = client_for()
        present(editor)

        responses = [require(editor), require(editor, deliverable_id=draft)]

        assert [r.status_code for r in responses] == [409, 409]
        assert {r.json()["detail"]["code"] for r in responses} == {"issued_deliverable_missing"}
        assert responses[1].json()["detail"]["deliverable_id"] == draft
        assert pauses_of(db) == [("authority_wait", True)]
        assert audit_trail(db) == [
            ("present", "ok"),
            ("require", "rejected"),
            ("require", "rejected"),
        ]

    def test_before_presenting_is_404(self, client_for, issued):
        response = require(client_for())

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "procedure_not_found"

    @pytest.mark.parametrize(
        ("changes", "field"),
        [
            ({"description": " "}, "description"),
            ({"received_on": "2026-13-01"}, "received_on"),
            ({"due_on": "2026-12-01"}, "due_on"),
            ({"tasks": []}, "tasks"),
            ({"tasks": ["ok", " "]}, "tasks"),
        ],
    )
    def test_invalid_fields_are_422_and_touch_nothing(self, db, client_for, issued, changes, field):
        editor = client_for()
        present(editor)

        response = require(editor, **changes)

        assert response.status_code == 422
        assert response.json()["detail"]["field"] == field
        assert db.deliverables[issued].status is DocumentStatus.ISSUED
        assert audit_trail(db)[-1] == ("require", "rejected")

    def test_a_second_requirement_needs_the_first_corrected(self, db, client_for, issued):
        editor = client_for()
        present(editor)
        require(editor)

        response = require(editor)

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "invalid_transition"
        assert response.json()["detail"]["status"] == "requirement"


class TestTasksAndCorrection:
    @pytest.fixture
    def requirement(self, client_for, issued):
        editor = client_for()
        present(editor)
        return require(editor).json()["requirements"][0]

    def test_a_task_is_marked_and_unmarked(self, db, client_for, requirement):
        task = requirement["tasks"][0]

        marked = toggle(client_for(), requirement, task)
        unmarked = toggle(client_for(), requirement, task, done=False)

        assert marked.status_code == 200
        assert marked.json()["requirements"][0]["tasks"][0]["done"] is True
        assert unmarked.json()["requirements"][0]["tasks"][0]["done"] is False
        assert audit_trail(db)[-2:] == [("update_task", "ok"), ("update_task", "ok")]

    def test_the_done_flag_must_be_a_boolean(self, client_for, requirement):
        response = client_for().patch(
            f"{REQUIREMENTS}/{requirement['id']}/tasks/{requirement['tasks'][0]['id']}",
            json={"done": "yes"},
        )

        assert response.status_code == 422
        assert response.json()["detail"]["field"] == "done"

    def test_unknown_requirement_or_task_is_404(self, client_for, requirement):
        unknown = "00000000-0000-0000-0000-000000000000"
        responses = [
            client_for().patch(
                f"{REQUIREMENTS}/{unknown}/tasks/{requirement['tasks'][0]['id']}",
                json={"done": True},
            ),
            client_for().patch(
                f"{REQUIREMENTS}/{requirement['id']}/tasks/{unknown}", json={"done": True}
            ),
            client_for().post(
                f"{REQUIREMENTS}/{unknown}/correct", json={"expected_resumption": EXPECTED}
            ),
        ]

        assert [r.status_code for r in responses] == [404, 404, 404]
        assert [r.json()["detail"]["code"] for r in responses] == [
            "requirement_not_found",
            "task_not_found",
            "requirement_not_found",
        ]

    def test_correcting_with_pending_tasks_is_409(self, db, client_for, requirement):
        toggle(client_for(), requirement, requirement["tasks"][0])

        response = correct(client_for(), requirement)

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "pending_tasks"
        assert audit_trail(db)[-1] == ("correct", "rejected")

    def test_correcting_reopens_the_authority_wait(self, db, client_for, requirement):
        all_done(client_for(), requirement)

        response = correct(client_for(), requirement)

        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "corrected"
        assert body["permissions"]["actions"] == ["require", "grant"]
        assert body["requirements"][0]["status"] == "corrected"
        assert body["requirements"][0]["completed_on"] == TODAY.isoformat()
        assert body["expected_answer"] == EXPECTED
        assert client_for().get(MUNICIPAL).json()["procedure"]["expected_answer"] == EXPECTED
        assert pauses_of(db) == [("authority_wait", False), ("authority_wait", True)]
        assert audit_trail(db)[-1] == ("correct", "ok")

    def test_tasks_of_a_corrected_requirement_are_locked(self, client_for, requirement):
        all_done(client_for(), requirement)
        correct(client_for(), requirement)

        response = toggle(client_for(), requirement, requirement["tasks"][0], done=False)

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "invalid_transition"

    def test_only_the_editing_team_changes_tasks(self, client_for, requirement):
        reader = client_for(role="administration")

        responses = [
            toggle(reader, requirement, requirement["tasks"][0]),
            correct(reader, requirement),
        ]

        assert [r.status_code for r in responses] == [403, 403]


class TestLicense:
    def test_a_license_is_granted_with_conditions_and_closes_the_wait(self, db, client_for):
        editor = client_for()
        present(editor)

        response = editor.post(
            f"{MUNICIPAL}/license",
            json={"conditions": ["Plazo de inicio de 6 meses (sample)", "Fianza (sample)"]},
        )

        assert response.status_code == 200
        body = response.json()
        assert (body["status"], body["granted_on"]) == ("granted", TODAY.isoformat())
        assert body["license_conditions"] == [
            "Plazo de inicio de 6 meses (sample)",
            "Fianza (sample)",
        ]
        assert body["permissions"] == {"can_edit_project": True, "actions": []}
        assert body["expected_answer"] is None
        assert pauses_of(db) == [("authority_wait", False)]
        assert audit_trail(db)[-1] == ("grant", "ok")

    @pytest.mark.parametrize("body", [{}, {"conditions": []}, {"conditions": [" "]}])
    def test_conditions_are_required(self, db, client_for, body):
        editor = client_for()
        present(editor)

        response = editor.post(f"{MUNICIPAL}/license", json=body)

        assert response.status_code == 422
        assert response.json()["detail"]["field"] == "conditions"
        assert audit_trail(db)[-1] == ("grant", "rejected")

    def test_a_license_is_not_granted_with_an_open_requirement(self, db, client_for, issued):
        editor = client_for()
        present(editor)
        require(editor)

        response = editor.post(f"{MUNICIPAL}/license", json={"conditions": ["x (sample)"]})

        assert response.status_code == 409
        assert response.json()["detail"]["code"] == "invalid_transition"

    def test_a_granted_license_is_final(self, client_for, issued):
        editor = client_for()
        present(editor)
        editor.post(f"{MUNICIPAL}/license", json={"conditions": ["x (sample)"]})

        responses = [
            require(editor),
            editor.post(f"{MUNICIPAL}/license", json={"conditions": ["y (sample)"]}),
        ]

        assert [r.status_code for r in responses] == [409, 409]


class TestRoutes:
    def test_other_methods_are_405(self, client_for):
        editor = client_for()
        present(editor)

        assert editor.delete(MUNICIPAL).status_code == 405
        assert editor.put(MUNICIPAL, json={}).status_code == 405
        assert editor.patch(MUNICIPAL, json={}).status_code == 405
        assert editor.get(REQUIREMENTS).status_code == 405
        assert editor.get(f"{MUNICIPAL}/license").status_code == 405

    def test_a_body_that_is_not_an_object_is_rejected(self, client_for):
        response = client_for().post(MUNICIPAL, json=["2027-01-01"])

        assert response.status_code == 422


def test_a_whole_procedure_keeps_the_dates_in_order(db, client_for, issued):
    editor = client_for()
    present(editor)
    requirement = require(editor).json()["requirements"][0]
    all_done(editor, requirement)
    correct(editor, requirement)
    second = require(editor, deliverable_id=issued)

    assert second.status_code == 409  # the deliverable is corrected, not issued
    granted = editor.post(f"{MUNICIPAL}/license", json={"conditions": ["x (sample)"]}).json()

    assert granted["status"] == "granted"
    assert granted["version"] == 6
    assert [r["status"] for r in granted["requirements"]] == ["corrected"]
    assert date.fromisoformat(granted["granted_on"]) >= date.fromisoformat(granted["presented_on"])
    assert audit_trail(db) == [
        ("present", "ok"),
        ("require", "ok"),
        ("update_task", "ok"),
        ("update_task", "ok"),
        ("correct", "ok"),
        ("require", "rejected"),
        ("grant", "ok"),
    ]

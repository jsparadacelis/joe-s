"""Change request routes of RGB-38 with simulated use cases.

Names fixed here:
- `backend.app.api.dependencies`: `list_change_requests_unit_of_work` (yields
  `ListChangeRequests`), `create_change_request_unit_of_work` (`CreateChangeRequest`),
  `edit_change_request_unit_of_work` (`EditChangeRequest`) and
  `transition_change_request_unit_of_work` (`TransitionChangeRequest`), overridable like the
  others; the router lives in `backend.app.api.change_request_routes` and is included by
  `backend.app.api.main.create_app`.
- GET /api/projects/{code}/change-requests -> ListChangeRequests.read(context, code): a list.
- POST /api/projects/{code}/change-requests -> CreateChangeRequest.execute(context, code, body)
  -> 201.
- PATCH /api/projects/{code}/change-requests/{change_request_id} ->
  EditChangeRequest.execute(context, code, change_request_id, body) -> 200.
- POST /api/projects/{code}/change-requests/{change_request_id}/transitions with
  {"action", "decision_date"?, "decision_medium"?} -> TransitionChangeRequest.execute(context,
  code, change_request_id, action, decision_date=..., decision_medium=...) -> 200.
- Shape: {id, origin, cause, description, impact, options, recommendation, decision,
  affected_documents, status, version, decision_date, decision_medium, decided_by,
  permissions: {can_edit, actions}}; `decision_date` is "YYYY-MM-DD" or null.
- Errors {"detail": {code, message, ...}}: project_not_found 404, change_request_not_found 404,
  forbidden 403 (+allowed), invalid_transition 409, change_request_locked 409, invalid_field
  422 (+field). Spanish messages: ProjectNotFound mentions «proyecto», ChangeRequestNotFound
  «cambio», Forbidden «permiso», InvalidTransition «transición» and ChangeRequestLocked
  «modificar».
"""

from contextlib import contextmanager
from unittest.mock import create_autospec

import pytest
from fastapi.testclient import TestClient

from backend.app.api.dependencies import (
    create_change_request_unit_of_work,
    edit_change_request_unit_of_work,
    get_settings,
    list_change_requests_unit_of_work,
    transition_change_request_unit_of_work,
)
from backend.app.api.main import create_app
from backend.app.changes.application.create_change_request import (
    CreateChangeRequest,
    CreateChangeRequestResult,
)
from backend.app.changes.application.edit_change_request import (
    EditChangeRequest,
    EditChangeRequestResult,
)
from backend.app.changes.application.list_change_requests import ListChangeRequests
from backend.app.changes.application.transition_change_request import (
    TransitionChangeRequest,
    TransitionChangeRequestResult,
)
from backend.app.changes.application.view import ChangeRequestView
from backend.app.changes.domain.change_request import ChangeRequestPermissions
from backend.app.changes.domain.errors import (
    ChangeRequestLocked,
    ChangeRequestNotFound,
    Forbidden,
    InvalidField,
    InvalidTransition,
    ProjectNotFound,
)
from backend.app.changes.domain.status import ChangeStatus
from backend.app.shared.config import Settings
from backend.tests.changes.application.support import (
    CHANGE_ID,
    CODE,
    DATA,
    DECIDERS,
    DELIVERABLE_ID,
    EDITORS,
    IMPACT,
    LINK,
    a_change,
    a_decided_change,
)

URL = f"/api/projects/{CODE}/change-requests"
ITEM = f"{URL}/{CHANGE_ID}"
TRANSITIONS = f"{ITEM}/transitions"
DECISION = {"action": "approve", "decision_date": "2026-12-15", "decision_medium": "email"}


def a_view(change=None, *, can_edit=True, actions=("analyze",)):
    return ChangeRequestView(
        change or a_change(), ChangeRequestPermissions(can_edit=can_edit, actions=actions)
    )


@pytest.fixture
def reader():
    use_case = create_autospec(ListChangeRequests, spec_set=True, instance=True)
    use_case.read.return_value = [a_view()]
    return use_case


@pytest.fixture
def creator():
    use_case = create_autospec(CreateChangeRequest, spec_set=True, instance=True)
    use_case.execute.return_value = CreateChangeRequestResult(a_view(), None)
    return use_case


@pytest.fixture
def editor():
    use_case = create_autospec(EditChangeRequest, spec_set=True, instance=True)
    use_case.execute.return_value = EditChangeRequestResult(a_view(), None)
    return use_case


@pytest.fixture
def transitioner():
    use_case = create_autospec(TransitionChangeRequest, spec_set=True, instance=True)
    use_case.execute.return_value = TransitionChangeRequestResult(
        a_view(a_decided_change(), can_edit=False, actions=("implement",)), None
    )
    return use_case


@pytest.fixture
def contexts():
    return []


@pytest.fixture
def client(reader, creator, editor, transitioner, contexts):
    app = create_app(Settings(_env_file=None))
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None)

    def unit(use_case):
        @contextmanager
        def fake_unit(context):
            contexts.append(context)
            yield use_case

        return lambda: fake_unit

    app.dependency_overrides[list_change_requests_unit_of_work] = unit(reader)
    app.dependency_overrides[create_change_request_unit_of_work] = unit(creator)
    app.dependency_overrides[edit_change_request_unit_of_work] = unit(editor)
    app.dependency_overrides[transition_change_request_unit_of_work] = unit(transitioner)
    return TestClient(app)


class TestGet:
    def test_answers_200_with_the_changes_of_the_project(self, client, reader, contexts):
        response = client.get(URL)

        assert response.status_code == 200
        body = response.json()
        assert isinstance(body, list) and len(body) == 1
        assert body[0] == {
            "id": CHANGE_ID,
            "origin": DATA["origin"],
            "cause": DATA["cause"],
            "description": DATA["description"],
            "impact": IMPACT,
            "options": DATA["options"],
            "recommendation": DATA["recommendation"],
            "decision": "",
            "affected_documents": [LINK, DELIVERABLE_ID],
            "status": "proposed",
            "version": 1,
            "decision_date": None,
            "decision_medium": None,
            "decided_by": None,
            "permissions": {"can_edit": True, "actions": ["analyze"]},
        }
        reader.read.assert_called_once_with(contexts[0], CODE)

    def test_a_decided_change_shows_its_decision(self, client, reader):
        reader.read.return_value = [
            a_view(a_decided_change(), can_edit=False, actions=("implement",))
        ]

        (body,) = client.get(URL).json()

        assert (body["status"], body["version"]) == ("approved", 3)
        assert (body["decision_date"], body["decision_medium"], body["decided_by"]) == (
            "2026-12-15",
            "email",
            "project-director",
        )
        assert body["permissions"] == {"can_edit": False, "actions": ["implement"]}

    def test_an_empty_project_answers_an_empty_list(self, client, reader):
        reader.read.return_value = []

        assert client.get(URL).json() == []

    def test_unknown_project_is_404(self, client, reader):
        reader.read.side_effect = ProjectNotFound(CODE)

        response = client.get(URL)

        assert response.status_code == 404
        detail = response.json()["detail"]
        assert detail["code"] == "project_not_found"
        assert detail["message"] == ProjectNotFound(CODE).message

    def test_the_messages_are_in_spanish(self):
        assert "proyecto" in ProjectNotFound(CODE).message.lower()
        assert "cambio" in ChangeRequestNotFound(CHANGE_ID).message.lower()
        assert "permiso" in Forbidden(DECIDERS).message.lower()
        assert "transición" in InvalidTransition(ChangeStatus.REJECTED, "implement").message
        assert "modificar" in ChangeRequestLocked(ChangeStatus.APPROVED).message


class TestPost:
    def test_answers_201_with_the_new_change(self, client, creator, contexts):
        response = client.post(URL, json=DATA)

        assert response.status_code == 201
        assert response.json()["id"] == CHANGE_ID
        assert response.json()["status"] == "proposed"
        creator.execute.assert_called_once_with(contexts[0], CODE, DATA)

    def test_the_body_reaches_the_domain_untouched(self, client, creator):
        data = {**DATA, "origin": "  Petición (sample) ", "extra": 1}

        client.post(URL, json=data)

        assert creator.execute.call_args.args[2] == data

    def test_unknown_project_is_404(self, client, creator):
        creator.execute.side_effect = ProjectNotFound(CODE)

        response = client.post(URL, json=DATA)

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "project_not_found"

    @pytest.mark.parametrize(
        ("error", "status", "code"),
        [
            (Forbidden(EDITORS), 403, "forbidden"),
            (InvalidField("impact.design", "es obligatoria"), 422, "invalid_field"),
        ],
    )
    def test_business_errors(self, client, creator, error, status, code):
        creator.execute.return_value = CreateChangeRequestResult(None, error)

        response = client.post(URL, json=DATA)

        assert response.status_code == status
        detail = response.json()["detail"]
        assert detail["code"] == code
        assert detail["message"] == error.message

    def test_forbidden_says_who_can_edit(self, client, creator):
        creator.execute.return_value = CreateChangeRequestResult(None, Forbidden(EDITORS))

        assert client.post(URL, json=DATA).json()["detail"]["allowed"] == EDITORS

    def test_an_invalid_field_says_which(self, client, creator):
        creator.execute.return_value = CreateChangeRequestResult(
            None, InvalidField("affected_documents", "no es un enlace ni un entregable")
        )

        assert client.post(URL, json=DATA).json()["detail"]["field"] == "affected_documents"


class TestPatch:
    def test_answers_200_with_the_edited_change(self, client, editor, contexts):
        response = client.patch(ITEM, json={"cause": "Otra (sample)"})

        assert response.status_code == 200
        assert response.json()["id"] == CHANGE_ID
        editor.execute.assert_called_once_with(
            contexts[0], CODE, CHANGE_ID, {"cause": "Otra (sample)"}
        )

    def test_unknown_change_is_404(self, client, editor):
        editor.execute.side_effect = ChangeRequestNotFound(CHANGE_ID)

        response = client.patch(ITEM, json={"cause": "x"})

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "change_request_not_found"

    def test_unknown_project_is_404(self, client, editor):
        editor.execute.side_effect = ProjectNotFound(CODE)

        assert client.patch(ITEM, json={"cause": "x"}).status_code == 404

    @pytest.mark.parametrize(
        ("error", "status", "code"),
        [
            (ChangeRequestLocked(ChangeStatus.APPROVED), 409, "change_request_locked"),
            (ChangeRequestLocked(ChangeStatus.REJECTED), 409, "change_request_locked"),
            (Forbidden(EDITORS), 403, "forbidden"),
            (InvalidField("cause", "es obligatorio"), 422, "invalid_field"),
        ],
    )
    def test_business_errors(self, client, editor, error, status, code):
        editor.execute.return_value = EditChangeRequestResult(None, error)

        response = client.patch(ITEM, json={"cause": "x"})

        assert response.status_code == status
        detail = response.json()["detail"]
        assert detail["code"] == code
        assert detail["message"] == error.message


class TestTransitions:
    def test_approving_passes_the_decision_and_answers_200(self, client, transitioner, contexts):
        response = client.post(TRANSITIONS, json=DECISION)

        assert response.status_code == 200
        assert response.json()["status"] == "approved"
        transitioner.execute.assert_called_once_with(
            contexts[0],
            CODE,
            CHANGE_ID,
            "approve",
            decision_date="2026-12-15",
            decision_medium="email",
        )

    def test_analyzing_needs_only_the_action(self, client, transitioner, contexts):
        client.post(TRANSITIONS, json={"action": "analyze"})

        transitioner.execute.assert_called_once_with(
            contexts[0], CODE, CHANGE_ID, "analyze", decision_date=None, decision_medium=None
        )

    def test_unknown_change_is_404(self, client, transitioner):
        transitioner.execute.side_effect = ChangeRequestNotFound(CHANGE_ID)

        response = client.post(TRANSITIONS, json=DECISION)

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "change_request_not_found"

    @pytest.mark.parametrize(
        ("error", "status", "code"),
        [
            (InvalidTransition(ChangeStatus.REJECTED, "implement"), 409, "invalid_transition"),
            (Forbidden(DECIDERS), 403, "forbidden"),
            (InvalidField("decision_date", "es obligatoria"), 422, "invalid_field"),
            (InvalidField("decision_medium", "no es válido"), 422, "invalid_field"),
        ],
    )
    def test_business_errors(self, client, transitioner, error, status, code):
        transitioner.execute.return_value = TransitionChangeRequestResult(None, error)

        response = client.post(TRANSITIONS, json=DECISION)

        assert response.status_code == status
        detail = response.json()["detail"]
        assert detail["code"] == code
        assert detail["message"] == error.message

    def test_forbidden_says_who_decides(self, client, transitioner):
        transitioner.execute.return_value = TransitionChangeRequestResult(None, Forbidden(DECIDERS))

        assert client.post(TRANSITIONS, json=DECISION).json()["detail"]["allowed"] == DECIDERS

    def test_an_invalid_decision_field_says_which(self, client, transitioner):
        transitioner.execute.return_value = TransitionChangeRequestResult(
            None, InvalidField("decision_medium", "no es válido")
        )

        detail = client.post(TRANSITIONS, json=DECISION).json()["detail"]

        assert detail["field"] == "decision_medium"

    def test_only_post_exists_under_transitions(self, client):
        assert client.get(TRANSITIONS).status_code in (404, 405)
        assert client.put(TRANSITIONS, json={}).status_code == 405

    def test_a_change_cannot_be_deleted(self, client):
        assert client.delete(ITEM).status_code == 405

"""Deliverable routes of RGB-36 with simulated use cases.

Names fixed here:
- backend.app.api.dependencies: list_deliverables_unit_of_work (yields ListDeliverables),
  create_deliverable_unit_of_work (CreateDeliverable),
  edit_deliverable_unit_of_work (EditDeliverable) and
  transition_deliverable_unit_of_work (TransitionDeliverable), overridable like the others.
- GET /api/projects/{code}/deliverables -> ListDeliverables.read(context, code): a JSON list.
- POST /api/projects/{code}/deliverables with {name, folder_link} -> CreateDeliverable.execute
  -> 201 with the deliverable.
- PATCH /api/projects/{code}/deliverables/{deliverable_id} with {name?, folder_link?} ->
  EditDeliverable.execute -> 200.
- POST /api/projects/{code}/deliverables/{deliverable_id}/transitions with {"action": "..."} ->
  TransitionDeliverable.execute -> 200.
- Shape of a deliverable: {id, name, phase, status, version, author, reviewer, approver,
  signatory, issued_at, folder_link, permissions: {can_edit, actions}}.
- Errors {"detail": {code, message, ...}}: project_not_found 404, deliverable_not_found 404,
  forbidden 403 (+allowed), invalid_transition 409, deliverable_locked 409, invalid_link 422,
  invalid_field 422.
"""

from contextlib import contextmanager
from unittest.mock import create_autospec

import pytest
from fastapi.testclient import TestClient

from backend.app.api.dependencies import (
    create_deliverable_unit_of_work,
    edit_deliverable_unit_of_work,
    get_settings,
    list_deliverables_unit_of_work,
    transition_deliverable_unit_of_work,
)
from backend.app.api.main import create_app
from backend.app.deliverables.application.create_deliverable import (
    CreateDeliverable,
    CreateDeliverableResult,
)
from backend.app.deliverables.application.edit_deliverable import (
    EditDeliverable,
    EditDeliverableResult,
)
from backend.app.deliverables.application.list_deliverables import ListDeliverables
from backend.app.deliverables.application.transition_deliverable import (
    TransitionDeliverable,
    TransitionDeliverableResult,
)
from backend.app.deliverables.application.view import DeliverableView
from backend.app.deliverables.domain.deliverable import (
    DeliverablePermissions,
    DocumentStatus,
)
from backend.app.deliverables.domain.errors import (
    DeliverableLocked,
    DeliverableNotFound,
    Forbidden,
    InvalidField,
    InvalidLink,
    InvalidTransition,
    ProjectNotFound,
)
from backend.app.shared.config import Settings
from backend.tests.deliverables.application.support import (
    CODE,
    DATA,
    LINK,
    a_deliverable,
)

URL = f"/api/projects/{CODE}/deliverables"
ITEM = f"{URL}/deliverable-1"
TRANSITIONS = f"{ITEM}/transitions"
EDITORS = [
    "Socio",
    "Director",
    "Director de proyecto",
    "Líder técnico",
    "Arquitecto",
    "Colaborador de obra",
]


def a_view(status=DocumentStatus.DRAFT, *, can_edit=True, actions=("submit", "archive")):
    return DeliverableView(
        a_deliverable(status), DeliverablePermissions(can_edit=can_edit, actions=actions)
    )


@pytest.fixture
def reader():
    use_case = create_autospec(ListDeliverables, spec_set=True, instance=True)
    use_case.read.return_value = [a_view()]
    return use_case


@pytest.fixture
def creator():
    use_case = create_autospec(CreateDeliverable, spec_set=True, instance=True)
    use_case.execute.return_value = CreateDeliverableResult(a_view(), None)
    return use_case


@pytest.fixture
def editor():
    use_case = create_autospec(EditDeliverable, spec_set=True, instance=True)
    use_case.execute.return_value = EditDeliverableResult(a_view(), None)
    return use_case


@pytest.fixture
def transitioner():
    use_case = create_autospec(TransitionDeliverable, spec_set=True, instance=True)
    use_case.execute.return_value = TransitionDeliverableResult(
        a_view(DocumentStatus.IN_REVIEW, actions=("return_to_draft", "approve", "archive")), None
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

    app.dependency_overrides[list_deliverables_unit_of_work] = unit(reader)
    app.dependency_overrides[create_deliverable_unit_of_work] = unit(creator)
    app.dependency_overrides[edit_deliverable_unit_of_work] = unit(editor)
    app.dependency_overrides[transition_deliverable_unit_of_work] = unit(transitioner)
    return TestClient(app)


class TestGet:
    def test_answers_200_with_a_list_of_deliverables(self, client, reader, contexts):
        response = client.get(URL)

        assert response.status_code == 200
        body = response.json()
        assert isinstance(body, list) and len(body) == 1
        assert set(body[0]) == {
            "id",
            "name",
            "phase",
            "status",
            "version",
            "author",
            "reviewer",
            "approver",
            "signatory",
            "issued_at",
            "folder_link",
            "permissions",
        }
        assert body[0]["id"] == "deliverable-1"
        assert (body[0]["status"], body[0]["version"]) == ("draft", 1)
        assert body[0]["permissions"] == {
            "can_edit": True,
            "actions": ["submit", "archive"],
        }
        reader.read.assert_called_once_with(contexts[0], CODE)

    def test_an_empty_project_answers_an_empty_list(self, client, reader):
        reader.read.return_value = []

        assert client.get(URL).json() == []

    def test_unknown_project_is_404(self, client, reader):
        reader.read.side_effect = ProjectNotFound(CODE)

        response = client.get(URL)

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "project_not_found"

    def test_the_messages_are_in_spanish(self):
        assert "entregable" in DeliverableNotFound().message.lower()
        assert "transición" in InvalidTransition(DocumentStatus.DRAFT, "issue").message.lower()


class TestPost:
    def test_answers_201_with_the_new_deliverable(self, client, creator, contexts):
        response = client.post(URL, json=DATA)

        assert response.status_code == 201
        assert response.json()["permissions"] == {
            "can_edit": True,
            "actions": ["submit", "archive"],
        }
        creator.execute.assert_called_once_with(contexts[0], CODE, DATA)

    def test_the_body_reaches_the_domain_untouched(self, client, creator):
        data = {"name": "  Planos (sample) ", "folder_link": LINK, "extra": 1}

        client.post(URL, json=data)

        assert creator.execute.call_args.args[2] == data

    def test_unknown_project_is_404(self, client, creator):
        creator.execute.side_effect = ProjectNotFound(CODE)

        assert client.post(URL, json=DATA).status_code == 404

    @pytest.mark.parametrize(
        ("error", "status", "code"),
        [
            (Forbidden(EDITORS), 403, "forbidden"),
            (InvalidLink(), 422, "invalid_link"),
            (InvalidField("name", "obligatorio"), 422, "invalid_field"),
        ],
    )
    def test_business_errors(self, client, creator, error, status, code):
        creator.execute.return_value = CreateDeliverableResult(None, error)

        response = client.post(URL, json=DATA)

        assert response.status_code == status
        detail = response.json()["detail"]
        assert detail["code"] == code
        assert detail["message"] == error.message

    def test_forbidden_says_who_can_edit(self, client, creator):
        creator.execute.return_value = CreateDeliverableResult(None, Forbidden(EDITORS))

        assert client.post(URL, json=DATA).json()["detail"]["allowed"] == EDITORS


class TestPatch:
    def test_answers_200_with_the_edited_deliverable(self, client, editor, contexts):
        response = client.patch(ITEM, json={"name": "Planos (sample)"})

        assert response.status_code == 200
        assert response.json()["id"] == "deliverable-1"
        editor.execute.assert_called_once_with(
            contexts[0], CODE, "deliverable-1", {"name": "Planos (sample)"}
        )

    def test_unknown_deliverable_is_404(self, client, editor):
        editor.execute.side_effect = DeliverableNotFound("deliverable-1")

        response = client.patch(ITEM, json={"name": "x"})

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "deliverable_not_found"

    @pytest.mark.parametrize(
        ("error", "status", "code"),
        [
            (DeliverableLocked(DocumentStatus.ISSUED), 409, "deliverable_locked"),
            (Forbidden(EDITORS), 403, "forbidden"),
            (InvalidLink(), 422, "invalid_link"),
        ],
    )
    def test_business_errors(self, client, editor, error, status, code):
        editor.execute.return_value = EditDeliverableResult(None, error)

        response = client.patch(ITEM, json={"name": "x"})

        assert response.status_code == status
        assert response.json()["detail"]["code"] == code


class TestTransitions:
    def test_answers_200_with_the_new_status(self, client, transitioner, contexts):
        response = client.post(TRANSITIONS, json={"action": "submit"})

        assert response.status_code == 200
        assert response.json()["status"] == "in_review"
        transitioner.execute.assert_called_once_with(contexts[0], CODE, "deliverable-1", "submit")

    def test_unknown_deliverable_is_404(self, client, transitioner):
        transitioner.execute.side_effect = DeliverableNotFound("deliverable-1")

        assert client.post(TRANSITIONS, json={"action": "submit"}).status_code == 404

    @pytest.mark.parametrize(
        ("error", "status", "code"),
        [
            (InvalidTransition(DocumentStatus.DRAFT, "issue"), 409, "invalid_transition"),
            (DeliverableLocked(DocumentStatus.ARCHIVED), 409, "deliverable_locked"),
            (Forbidden(["Líder técnico"]), 403, "forbidden"),
        ],
    )
    def test_business_errors(self, client, transitioner, error, status, code):
        transitioner.execute.return_value = TransitionDeliverableResult(None, error)

        response = client.post(TRANSITIONS, json={"action": "issue"})

        assert response.status_code == status
        detail = response.json()["detail"]
        assert detail["code"] == code
        assert detail["message"] == error.message

    def test_only_post_exists_under_transitions(self, client):
        assert client.get(TRANSITIONS).status_code in (404, 405)
        assert client.put(TRANSITIONS, json={}).status_code == 405

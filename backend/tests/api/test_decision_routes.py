"""Decision routes of RGB-39 with simulated use cases.

Names fixed here:
- `backend.app.api.dependencies`: `list_decisions_unit_of_work` (yields `ListDecisions`) and
  `record_decision_unit_of_work` (`RecordDecision`), overridable like the others.
- `GET /api/projects/{code}/decisions` -> `ListDecisions.read(context, code)`: a JSON list.
- `POST /api/projects/{code}/decisions` with `{summary, decided_by, decided_on, supersedes?}` ->
  `RecordDecision.execute(context, code, body)` -> 201.
- No PATCH, PUT nor DELETE: decisions are immutable (405).
- Shape: `{id, summary, decided_by, decided_on, recorded_by, supersedes, superseded_by,
  permissions: {can_supersede}}`.
- Errors `{"detail": {code, message, ...}}`: project_not_found / decision_not_found 404,
  forbidden 403 (+allowed), decision_already_superseded 409, invalid_field 422 (+field).
"""

from contextlib import contextmanager
from unittest.mock import create_autospec

import pytest
from fastapi.testclient import TestClient

from backend.app.api.dependencies import (
    get_settings,
    list_decisions_unit_of_work,
    record_decision_unit_of_work,
)
from backend.app.api.main import create_app
from backend.app.risks.application.list_decisions import ListDecisions
from backend.app.risks.application.record_decision import RecordDecision
from backend.app.risks.application.view import DecisionResult, DecisionView
from backend.app.risks.domain.errors import (
    DecisionAlreadySuperseded,
    DecisionNotFound,
    Forbidden,
    InvalidField,
    ProjectNotFound,
)
from backend.app.shared.config import Settings
from backend.tests.risks.application.support import (
    CODE,
    DECIDED_BY,
    DECISION_DATA,
    SUMMARY,
    a_decision,
)

URL = f"/api/projects/{CODE}/decisions"
ITEM = f"{URL}/decision-1"
EDITORS = ["Socio", "Director"]


def a_view(can_supersede=True, **changes):
    return DecisionView(a_decision(**changes), can_supersede)


@pytest.fixture
def reader():
    use_case = create_autospec(ListDecisions, spec_set=True, instance=True)
    use_case.read.return_value = [
        a_view(False, superseded_by="decision-2"),
        a_view(id="decision-2", supersedes="decision-1"),
    ]
    return use_case


@pytest.fixture
def recorder():
    use_case = create_autospec(RecordDecision, spec_set=True, instance=True)
    use_case.execute.return_value = DecisionResult(a_view(id="decision-2"), None)
    return use_case


@pytest.fixture
def contexts():
    return []


@pytest.fixture
def client(reader, recorder, contexts):
    app = create_app(Settings(_env_file=None))
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None)

    def unit(use_case):
        @contextmanager
        def fake_unit(context):
            contexts.append(context)
            yield use_case

        return lambda: fake_unit

    app.dependency_overrides[list_decisions_unit_of_work] = unit(reader)
    app.dependency_overrides[record_decision_unit_of_work] = unit(recorder)
    return TestClient(app)


class TestGet:
    def test_answers_200_with_the_decisions_linked_both_ways(self, client, reader, contexts):
        response = client.get(URL)

        assert response.status_code == 200
        first, second = response.json()
        assert first == {
            "id": "decision-1",
            "summary": SUMMARY,
            "decided_by": DECIDED_BY,
            "decided_on": "2026-12-10",
            "recorded_by": "demo-user",
            "supersedes": None,
            "superseded_by": "decision-2",
            "permissions": {"can_supersede": False},
        }
        assert (second["id"], second["supersedes"], second["permissions"]) == (
            "decision-2",
            "decision-1",
            {"can_supersede": True},
        )
        reader.read.assert_called_once_with(contexts[0], CODE)

    def test_unknown_project_is_404(self, client, reader):
        reader.read.side_effect = ProjectNotFound(CODE)

        response = client.get(URL)

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "project_not_found"


class TestPost:
    def test_answers_201_with_the_new_decision(self, client, recorder, contexts):
        response = client.post(URL, json=DECISION_DATA)

        assert response.status_code == 201
        assert response.json()["id"] == "decision-2"
        recorder.execute.assert_called_once_with(contexts[0], CODE, DECISION_DATA)

    def test_superseding_passes_the_body_untouched(self, client, recorder):
        data = {**DECISION_DATA, "supersedes": "decision-1"}

        client.post(URL, json=data)

        assert recorder.execute.call_args.args[2] == data

    @pytest.mark.parametrize(
        ("error", "status", "code"),
        [
            (Forbidden(EDITORS), 403, "forbidden"),
            (DecisionAlreadySuperseded("decision-1"), 409, "decision_already_superseded"),
            (InvalidField("decided_on", "no puede ser futura"), 422, "invalid_field"),
        ],
    )
    def test_business_errors(self, client, recorder, error, status, code):
        recorder.execute.return_value = DecisionResult(None, error)

        response = client.post(URL, json=DECISION_DATA)

        assert response.status_code == status
        detail = response.json()["detail"]
        assert (detail["code"], detail["message"]) == (code, error.message)

    def test_forbidden_says_who_can_record(self, client, recorder):
        recorder.execute.return_value = DecisionResult(None, Forbidden(EDITORS))

        assert client.post(URL, json=DECISION_DATA).json()["detail"]["allowed"] == EDITORS

    def test_an_invalid_field_is_named(self, client, recorder):
        recorder.execute.return_value = DecisionResult(None, InvalidField("summary", "vacío"))

        assert client.post(URL, json=DECISION_DATA).json()["detail"]["field"] == "summary"

    @pytest.mark.parametrize(
        ("error", "code"),
        [
            (ProjectNotFound(CODE), "project_not_found"),
            (DecisionNotFound("decision-9"), "decision_not_found"),
        ],
    )
    def test_not_found_is_404(self, client, recorder, error, code):
        recorder.execute.side_effect = error

        response = client.post(URL, json={**DECISION_DATA, "supersedes": "decision-9"})

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == code


class TestImmutability:
    def test_a_decision_cannot_be_edited_nor_deleted(self, client):
        assert client.patch(ITEM, json={"summary": "x"}).status_code in (404, 405)
        assert client.put(ITEM, json={"summary": "x"}).status_code in (404, 405)
        assert client.delete(ITEM).status_code in (404, 405)

    def test_the_messages_are_in_spanish(self):
        assert "decisión" in DecisionNotFound("decision-9").message.lower()
        assert "sustituida" in DecisionAlreadySuperseded("decision-1").message.lower()

"""Risk and issue routes of RGB-39 with simulated use cases.

Names fixed here:
- `backend.app.api.dependencies`: `list_risks_unit_of_work` (yields `ListRisks`),
  `create_risk_unit_of_work` (`CreateRisk`), `propose_risk_unit_of_work`
  (`ProposeRiskFromAlert`), `edit_risk_unit_of_work` (`EditRisk`) and
  `transition_risk_unit_of_work` (`TransitionRisk`), overridable like the others.
- `GET /api/projects/{code}/risks` -> `ListRisks.read(context, code)`: a JSON list.
- `POST /api/projects/{code}/risks` -> `CreateRisk.execute(context, code, body)` -> 201.
- `POST /api/projects/{code}/risks/from-alert` -> `ProposeRiskFromAlert.execute(context, code,
  body)` -> 201.
- `PATCH /api/projects/{code}/risks/{risk_id}` -> `EditRisk.execute(context, code, risk_id,
  body)` -> 200.
- `POST /api/projects/{code}/risks/{risk_id}/transitions` with `{action, reason?}` ->
  `TransitionRisk.execute(context, code, risk_id, action, reason)` -> 200.
- Shape: `{id, kind, status, description, impact, owner_id, response, review_on, origin_alert,
  dismissal_reason, from_risk_id, issue_id, version, permissions: {can_edit, actions}}`.
- Errors `{"detail": {code, message, ...}}`: project_not_found / risk_not_found 404,
  forbidden 403 (+allowed), invalid_transition / risk_locked / alert_already_proposed 409,
  invalid_field 422 (+field), unknown_alert 422.
"""

from contextlib import contextmanager
from unittest.mock import create_autospec

import pytest
from fastapi.testclient import TestClient

from backend.app.api.dependencies import (
    create_risk_unit_of_work,
    edit_risk_unit_of_work,
    get_settings,
    list_risks_unit_of_work,
    propose_risk_unit_of_work,
    transition_risk_unit_of_work,
)
from backend.app.api.main import create_app
from backend.app.risks.application.create_risk import CreateRisk
from backend.app.risks.application.edit_risk import EditRisk
from backend.app.risks.application.list_risks import ListRisks
from backend.app.risks.application.propose_risk_from_alert import ProposeRiskFromAlert
from backend.app.risks.application.transition_risk import TransitionRisk
from backend.app.risks.application.view import RiskResult, RiskView
from backend.app.risks.domain.errors import (
    AlertAlreadyProposed,
    Forbidden,
    InvalidField,
    InvalidTransition,
    ProjectNotFound,
    RiskLocked,
    RiskNotFound,
    UnknownAlert,
)
from backend.app.risks.domain.risk import RiskPermissions, RiskStatus
from backend.app.shared.config import Settings
from backend.tests.risks.application.support import CODE, OWNER, RISK_DATA, a_risk

URL = f"/api/projects/{CODE}/risks"
FROM_ALERT = f"{URL}/from-alert"
ITEM = f"{URL}/risk-1"
TRANSITIONS = f"{ITEM}/transitions"
EDITORS = [
    "Socio",
    "Director",
    "Director de proyecto",
    "Líder técnico",
    "Arquitecto",
    "Colaborador de obra",
]
FIELDS = {
    "id",
    "kind",
    "status",
    "description",
    "impact",
    "owner_id",
    "response",
    "review_on",
    "origin_alert",
    "dismissal_reason",
    "from_risk_id",
    "issue_id",
    "version",
    "permissions",
}


def a_view(status=RiskStatus.OPEN, *, can_edit=True, actions=("close", "occur"), **changes):
    return RiskView(a_risk(status, **changes), RiskPermissions(can_edit=can_edit, actions=actions))


@pytest.fixture
def reader():
    use_case = create_autospec(ListRisks, spec_set=True, instance=True)
    use_case.read.return_value = [a_view()]
    return use_case


@pytest.fixture
def creator():
    use_case = create_autospec(CreateRisk, spec_set=True, instance=True)
    use_case.execute.return_value = RiskResult(a_view(), None)
    return use_case


@pytest.fixture
def proposer():
    use_case = create_autospec(ProposeRiskFromAlert, spec_set=True, instance=True)
    use_case.execute.return_value = RiskResult(
        a_view(
            RiskStatus.PROPOSED,
            actions=("accept", "dismiss"),
            owner_id=None,
            origin_alert="pre_1980_building",
        ),
        None,
    )
    return use_case


@pytest.fixture
def editor():
    use_case = create_autospec(EditRisk, spec_set=True, instance=True)
    use_case.execute.return_value = RiskResult(a_view(version=2), None)
    return use_case


@pytest.fixture
def transitioner():
    use_case = create_autospec(TransitionRisk, spec_set=True, instance=True)
    use_case.execute.return_value = RiskResult(
        a_view(RiskStatus.CLOSED, can_edit=False, actions=(), issue_id="issue-1", version=2),
        None,
    )
    return use_case


@pytest.fixture
def contexts():
    return []


@pytest.fixture
def client(reader, creator, proposer, editor, transitioner, contexts):
    app = create_app(Settings(_env_file=None))
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None)

    def unit(use_case):
        @contextmanager
        def fake_unit(context):
            contexts.append(context)
            yield use_case

        return lambda: fake_unit

    app.dependency_overrides[list_risks_unit_of_work] = unit(reader)
    app.dependency_overrides[create_risk_unit_of_work] = unit(creator)
    app.dependency_overrides[propose_risk_unit_of_work] = unit(proposer)
    app.dependency_overrides[edit_risk_unit_of_work] = unit(editor)
    app.dependency_overrides[transition_risk_unit_of_work] = unit(transitioner)
    return TestClient(app)


def assert_error(response, status, code, error=None):
    assert response.status_code == status
    detail = response.json()["detail"]
    assert detail["code"] == code
    assert isinstance(detail["message"], str) and detail["message"]
    if error is not None:
        assert detail["message"] == error.message


class TestGet:
    def test_answers_200_with_a_list_of_risks(self, client, reader, contexts):
        response = client.get(URL)

        assert response.status_code == 200
        (item,) = response.json()
        assert set(item) == FIELDS
        assert (item["id"], item["kind"], item["status"], item["impact"]) == (
            "risk-1",
            "risk",
            "open",
            "high",
        )
        assert (item["owner_id"], item["review_on"], item["version"]) == (
            OWNER,
            "2027-01-15",
            1,
        )
        assert item["permissions"] == {"can_edit": True, "actions": ["close", "occur"]}
        reader.read.assert_called_once_with(contexts[0], CODE)

    def test_an_empty_project_answers_an_empty_list(self, client, reader):
        reader.read.return_value = []

        assert client.get(URL).json() == []

    def test_unknown_project_is_404(self, client, reader):
        reader.read.side_effect = ProjectNotFound(CODE)

        assert_error(client.get(URL), 404, "project_not_found")


class TestPost:
    def test_answers_201_with_the_new_risk(self, client, creator, contexts):
        response = client.post(URL, json=RISK_DATA)

        assert response.status_code == 201
        assert set(response.json()) == FIELDS
        creator.execute.assert_called_once_with(contexts[0], CODE, RISK_DATA)

    def test_the_body_reaches_the_domain_untouched(self, client, creator):
        data = {**RISK_DATA, "description": "  x ", "extra": 1}

        client.post(URL, json=data)

        assert creator.execute.call_args.args[2] == data

    def test_unknown_project_is_404(self, client, creator):
        creator.execute.side_effect = ProjectNotFound(CODE)

        assert_error(client.post(URL, json=RISK_DATA), 404, "project_not_found")

    @pytest.mark.parametrize(
        ("error", "status", "code"),
        [
            (Forbidden(EDITORS), 403, "forbidden"),
            (InvalidField("owner_id", "no es miembro del estudio"), 422, "invalid_field"),
        ],
    )
    def test_business_errors(self, client, creator, error, status, code):
        creator.execute.return_value = RiskResult(None, error)

        assert_error(client.post(URL, json=RISK_DATA), status, code, error)

    def test_forbidden_says_who_can_edit(self, client, creator):
        creator.execute.return_value = RiskResult(None, Forbidden(EDITORS))

        assert client.post(URL, json=RISK_DATA).json()["detail"]["allowed"] == EDITORS

    def test_an_invalid_field_is_named(self, client, creator):
        creator.execute.return_value = RiskResult(None, InvalidField("impact", "no es válido"))

        assert client.post(URL, json=RISK_DATA).json()["detail"]["field"] == "impact"


class TestFromAlert:
    def test_answers_201_with_the_proposed_risk(self, client, proposer, contexts):
        response = client.post(FROM_ALERT, json={"alert_code": "pre_1980_building"})

        assert response.status_code == 201
        body = response.json()
        assert (body["status"], body["origin_alert"], body["owner_id"]) == (
            "proposed",
            "pre_1980_building",
            None,
        )
        assert body["permissions"]["actions"] == ["accept", "dismiss"]
        proposer.execute.assert_called_once_with(
            contexts[0], CODE, {"alert_code": "pre_1980_building"}
        )

    def test_from_alert_is_not_taken_as_a_risk_id(self, client, editor, transitioner):
        client.post(FROM_ALERT, json={"alert_code": "steep_slope"})

        editor.execute.assert_not_called()
        transitioner.execute.assert_not_called()

    @pytest.mark.parametrize(
        ("error", "status", "code"),
        [
            (UnknownAlert("steep_slope"), 422, "unknown_alert"),
            (AlertAlreadyProposed("steep_slope"), 409, "alert_already_proposed"),
            (Forbidden(EDITORS), 403, "forbidden"),
            (InvalidField("alert_code", "es obligatorio"), 422, "invalid_field"),
        ],
    )
    def test_business_errors(self, client, proposer, error, status, code):
        proposer.execute.return_value = RiskResult(None, error)

        assert_error(
            client.post(FROM_ALERT, json={"alert_code": "steep_slope"}), status, code, error
        )

    def test_unknown_project_is_404(self, client, proposer):
        proposer.execute.side_effect = ProjectNotFound(CODE)

        assert_error(
            client.post(FROM_ALERT, json={"alert_code": "steep_slope"}), 404, "project_not_found"
        )


class TestPatch:
    def test_answers_200_with_the_edited_risk(self, client, editor, contexts):
        response = client.patch(ITEM, json={"description": "Otra (sample)"})

        assert response.status_code == 200
        assert response.json()["version"] == 2
        editor.execute.assert_called_once_with(
            contexts[0], CODE, "risk-1", {"description": "Otra (sample)"}
        )

    def test_unknown_risk_is_404(self, client, editor):
        editor.execute.side_effect = RiskNotFound("risk-1")

        assert_error(client.patch(ITEM, json={"description": "x"}), 404, "risk_not_found")

    @pytest.mark.parametrize(
        ("error", "status", "code"),
        [
            (RiskLocked(RiskStatus.CLOSED), 409, "risk_locked"),
            (Forbidden(EDITORS), 403, "forbidden"),
            (InvalidField("review_on", "no es una fecha"), 422, "invalid_field"),
        ],
    )
    def test_business_errors(self, client, editor, error, status, code):
        editor.execute.return_value = RiskResult(None, error)

        assert_error(client.patch(ITEM, json={"description": "x"}), status, code, error)


class TestTransitions:
    def test_answers_200_with_the_new_status(self, client, transitioner, contexts):
        response = client.post(TRANSITIONS, json={"action": "occur"})

        assert response.status_code == 200
        assert (response.json()["status"], response.json()["issue_id"]) == ("closed", "issue-1")
        transitioner.execute.assert_called_once_with(contexts[0], CODE, "risk-1", "occur", None)

    def test_the_reason_reaches_the_use_case(self, client, transitioner, contexts):
        client.post(TRANSITIONS, json={"action": "dismiss", "reason": "No aplica (sample)"})

        transitioner.execute.assert_called_once_with(
            contexts[0], CODE, "risk-1", "dismiss", "No aplica (sample)"
        )

    def test_unknown_risk_is_404(self, client, transitioner):
        transitioner.execute.side_effect = RiskNotFound("risk-1")

        assert_error(client.post(TRANSITIONS, json={"action": "close"}), 404, "risk_not_found")

    @pytest.mark.parametrize(
        ("error", "status", "code"),
        [
            (InvalidTransition(RiskStatus.CLOSED, "close"), 409, "invalid_transition"),
            (Forbidden(EDITORS), 403, "forbidden"),
            (InvalidField("reason", "es obligatorio"), 422, "invalid_field"),
        ],
    )
    def test_business_errors(self, client, transitioner, error, status, code):
        transitioner.execute.return_value = RiskResult(None, error)

        assert_error(client.post(TRANSITIONS, json={"action": "close"}), status, code, error)

    def test_only_post_exists_under_transitions(self, client):
        assert client.get(TRANSITIONS).status_code in (404, 405)
        assert client.put(TRANSITIONS, json={}).status_code == 405

    def test_risks_are_never_deleted(self, client):
        assert client.delete(ITEM).status_code == 405


class TestMessages:
    def test_the_messages_are_in_spanish(self):
        assert "riesgo" in RiskNotFound("risk-1").message.lower()
        assert "permiso" in Forbidden(EDITORS).message.lower()
        assert "alerta" in UnknownAlert("steep_slope").message.lower()
        assert "alerta" in AlertAlreadyProposed("steep_slope").message.lower()
        assert "cerrad" in RiskLocked(RiskStatus.CLOSED).message.lower()

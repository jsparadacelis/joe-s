"""GET /api/notices with a simulated use case: the contract shape, read only and 401."""

from contextlib import contextmanager
from datetime import date
from unittest.mock import create_autospec

import pytest
from fastapi.testclient import TestClient

from backend.app.api.dependencies import get_settings, notices_unit_of_work
from backend.app.api.main import create_app
from backend.app.study.domain.context import Role
from backend.app.timing.application.overdue_notices import NoticeList, OverdueNotices
from backend.app.timing.domain.notice import PauseOverdueNotice
from backend.app.timing.domain.time_tracking import PauseReason
from backend.tests.api.auth_support import dev_settings, supabase_client

URL = "/api/notices"


def a_notice(**overrides):
    values = {
        "project_code": "PRY-2026-003",
        "project_name": "Vivienda ficticia",
        "phase": 3,
        "reason": PauseReason.CLIENT_WAIT,
        "expected_resumption": date(2026, 12, 1),
        "days_overdue": 9,
    }
    return PauseOverdueNotice(**{**values, **overrides})


@pytest.fixture
def use_case():
    return create_autospec(OverdueNotices, spec_set=True, instance=True)


def make_client(use_case, **settings_overrides):
    settings = dev_settings(**settings_overrides)
    app = create_app(settings)
    app.dependency_overrides[get_settings] = lambda: settings
    contexts = []

    @contextmanager
    def fake_unit(context):
        contexts.append(context)
        yield use_case

    app.dependency_overrides[notices_unit_of_work] = lambda: fake_unit
    client = TestClient(app)
    client.contexts = contexts
    return client


def test_answers_the_notices_and_the_count_with_the_contract_shape(use_case):
    use_case.execute.return_value = NoticeList(
        [
            a_notice(),
            a_notice(
                project_code="PRY-2026-004",
                project_name="Nave ficticia",
                phase=5,
                reason=PauseReason.INTERNAL_DECISION,
                expected_resumption=date(2026, 12, 9),
                days_overdue=1,
            ),
        ]
    )

    response = make_client(use_case).get(URL)

    assert response.status_code == 200
    assert response.json() == {
        "notices": [
            {
                "kind": "pause_overdue",
                "project_code": "PRY-2026-003",
                "project_name": "Vivienda ficticia",
                "phase": 3,
                "reason": "client_wait",
                "expected_resumption": "2026-12-01",
                "days_overdue": 9,
            },
            {
                "kind": "pause_overdue",
                "project_code": "PRY-2026-004",
                "project_name": "Nave ficticia",
                "phase": 5,
                "reason": "internal_decision",
                "expected_resumption": "2026-12-09",
                "days_overdue": 1,
            },
        ],
        "count": 2,
    }


def test_no_notices_is_an_empty_list_and_a_zero_count(use_case):
    use_case.execute.return_value = NoticeList([])

    response = make_client(use_case).get(URL)

    assert response.json() == {"notices": [], "count": 0}


@pytest.mark.parametrize("role", [r.value for r in Role])
def test_any_person_of_the_study_may_ask(use_case, role):
    use_case.execute.return_value = NoticeList([])
    client = make_client(use_case, dev_role=role)

    assert client.get(URL).status_code == 200
    assert client.contexts[0].role.value == role


def test_the_use_case_receives_the_request_context(use_case):
    use_case.execute.return_value = NoticeList([])
    client = make_client(use_case, dev_user_id="someone")

    client.get(URL)

    use_case.execute.assert_called_once_with(client.contexts[0])
    assert client.contexts[0].user_id == "someone"


@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_it_only_reads(use_case, method):
    client = make_client(use_case)

    assert getattr(client, method)(URL).status_code == 405
    use_case.execute.assert_not_called()


def test_without_a_token_it_answers_401_with_the_general_error_shape():
    response = supabase_client(None).get(URL)

    assert response.status_code == 401
    assert response.json()["detail"]["code"] == "unauthenticated"

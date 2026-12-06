"""RGB-11 (B) contract of the next milestone routes.

- GET /api/projects/{code}/next-milestone -> 200 {name, due_on, can_edit}; 404 project_not_found.
- PUT /api/projects/{code}/next-milestone {name, due_on} -> 200 {name, due_on, can_edit: true};
  403 no_authority (with `allowed`), 422 required_field / invalid_field (with `field`), 404.
"""

from contextlib import contextmanager
from datetime import date
from unittest.mock import create_autospec

import pytest
from fastapi.testclient import TestClient

from backend.app.api.dependencies import get_settings, next_milestone_unit_of_work
from backend.app.api.main import create_app
from backend.app.lifecycle.application.next_milestone_service import (
    MilestoneChange,
    MilestoneView,
    NextMilestoneService,
)
from backend.app.lifecycle.domain.errors import (
    InvalidMilestoneField,
    NoMilestoneAuthority,
    ProjectNotFound,
    RequiredMilestoneField,
)
from backend.app.shared.config import Settings

URL = "/api/projects/PRY-2026-001/next-milestone"


@pytest.fixture
def service():
    return create_autospec(NextMilestoneService, spec_set=True, instance=True)


@pytest.fixture
def client(service):
    app = create_app(Settings(_env_file=None))
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None)

    @contextmanager
    def fake_unit(context):
        yield service

    app.dependency_overrides[next_milestone_unit_of_work] = lambda: fake_unit
    return TestClient(app)


class TestRead:
    def test_returns_name_date_and_permission(self, client, service):
        service.read.return_value = MilestoneView("Review (sample)", date(2026, 12, 10), True)

        response = client.get(URL)

        assert response.status_code == 200
        assert response.json() == {
            "name": "Review (sample)",
            "due_on": "2026-12-10",
            "can_edit": True,
        }
        assert service.read.call_args.args[1] == "PRY-2026-001"

    def test_an_empty_milestone_reads_as_nulls(self, client, service):
        service.read.return_value = MilestoneView(None, None, False)

        assert client.get(URL).json() == {"name": None, "due_on": None, "can_edit": False}

    def test_an_unknown_project_is_404(self, client, service):
        service.read.side_effect = ProjectNotFound("PRY-2026-001")

        response = client.get(URL)

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "project_not_found"


class TestChange:
    def test_saves_and_answers_with_the_milestone(self, client, service):
        service.change.return_value = MilestoneChange(
            view=MilestoneView("Review (sample)", date(2026, 12, 10), True)
        )

        response = client.put(URL, json={"name": "Review (sample)", "due_on": "2026-12-10"})

        assert response.status_code == 200
        assert response.json() == {
            "name": "Review (sample)",
            "due_on": "2026-12-10",
            "can_edit": True,
        }
        assert service.change.call_args.args[1:] == (
            "PRY-2026-001",
            "Review (sample)",
            "2026-12-10",
        )

    def test_missing_keys_reach_the_domain_as_none(self, client, service):
        service.change.return_value = MilestoneChange(error=RequiredMilestoneField("name"))

        response = client.put(URL, json={})

        assert service.change.call_args.args[2:] == (None, None)
        assert response.status_code == 422

    def test_values_of_any_type_reach_the_domain(self, client, service):
        service.change.return_value = MilestoneChange(
            error=InvalidMilestoneField("name", "debe ser un texto")
        )

        client.put(URL, json={"name": 12, "due_on": "2026-12-10"})

        assert service.change.call_args.args[2] == 12

    def test_without_authority_is_403_and_says_who_can(self, client, service):
        allowed = ["Socio", "Director", "Director de proyecto"]
        service.change.return_value = MilestoneChange(error=NoMilestoneAuthority(allowed))

        response = client.put(URL, json={"name": "Review", "due_on": "2026-12-10"})

        assert response.status_code == 403
        detail = response.json()["detail"]
        assert detail["code"] == "no_authority"
        assert detail["allowed"] == allowed
        assert detail["message"].startswith("No tienes autoridad")

    @pytest.mark.parametrize(
        "error",
        [
            RequiredMilestoneField("name"),
            InvalidMilestoneField("due_on", "no es una fecha existente"),
        ],
    )
    def test_an_invalid_field_is_422_with_the_field(self, client, service, error):
        service.change.return_value = MilestoneChange(error=error)

        response = client.put(URL, json={"name": "", "due_on": "2026-02-30"})

        assert response.status_code == 422
        assert response.json()["detail"] == {
            "code": error.code,
            "message": error.message,
            "field": error.field,
        }

    def test_an_unknown_project_is_404(self, client, service):
        service.change.side_effect = ProjectNotFound("PRY-2026-001")

        response = client.put(URL, json={"name": "Review", "due_on": "2026-12-10"})

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "project_not_found"

    def test_a_body_that_is_not_an_object_is_422_not_500(self, client):
        response = client.put(URL, json=["Review"])

        assert response.status_code == 422

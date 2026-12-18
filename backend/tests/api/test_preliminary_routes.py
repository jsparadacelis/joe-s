"""Preliminary-package routes of RGB-35 with simulated use cases.

Names fixed here:
- backend.app.api.dependencies: preliminary_package_unit_of_work (yields GetPackage),
  update_preliminary_package_unit_of_work (UpdatePackage) and
  promote_preliminary_package_unit_of_work (PromotePackage), overridable like the others.
- backend.app.preliminary.application.view: live_view(project, stored, *, editor, promoter) and
  frozen_view(project, frozen_content) -> ProjectPackage.
- GET /api/projects/{code}/preliminary-package -> GetPackage.read(context, code); PUT with
  {"fields": {...}} -> UpdatePackage.execute(context, code, fields); POST .../promote (no body)
  -> PromotePackage.execute(context, code).
- Shape of a package: {code, phase, frozen_version, fields: {alternatives, target_cost,
  materiality_links, client_approval}, completeness: {missing, alternatives_studied,
  target_cost_set, materiality_links_added, client_approval_recorded, complete},
  permissions: {can_edit, can_promote}}.
- Promote 200: {code, action, previous_phase, current_phase, frozen_version, package}.
- Errors {"detail": {code, message, ...}}: ProjectNotFound 404, PackageNotFound 404, NoAuthority
  403 (+allowed), PackageNotEditable 409, IncompleteDeliverable 422 (+missing), field errors 422
  (+field), InvalidPackageRequest 422. PromotionRejected maps like the error it wraps.
"""

from contextlib import contextmanager
from unittest.mock import create_autospec

import pytest
from fastapi.testclient import TestClient

from backend.app.api.dependencies import (
    get_settings,
    preliminary_package_unit_of_work,
    promote_preliminary_package_unit_of_work,
    update_preliminary_package_unit_of_work,
)
from backend.app.api.main import create_app
from backend.app.lifecycle.application.promotion_service import Transition
from backend.app.lifecycle.domain.errors import NoAuthority, NoNextPhase
from backend.app.preliminary.application.get_package import GetPackage
from backend.app.preliminary.application.promote_package import (
    PromotePackage,
    PromotePackageResult,
)
from backend.app.preliminary.application.update_package import UpdatePackage, UpdatePackageResult
from backend.app.preliminary.application.view import frozen_view, live_view
from backend.app.preliminary.domain.errors import (
    IncompletePackage,
    InvalidPackageField,
    InvalidPackageRequest,
    PackageNotEditable,
    PackageNotFound,
    ProjectNotFound,
    PromotionRejected,
    UnknownPackageField,
)
from backend.app.shared.config import Settings
from backend.tests.preliminary.application.support import FIELDS, a_project

CODE = "PRY-2026-001"
URL = f"/api/projects/{CODE}/preliminary-package"
PROMOTE = f"{URL}/promote"
EDITORS = [
    "Socio",
    "Director",
    "Director de proyecto",
    "Líder técnico",
    "Arquitecto",
    "Colaborador de obra",
]


def a_package(phase=3, stored=FIELDS, editor=True, promoter=True):
    return live_view(a_project(phase), stored, editor=editor, promoter=promoter)


def a_frozen():
    return frozen_view(a_project(4), {"preliminary_package": FIELDS})


@pytest.fixture
def reader():
    use_case = create_autospec(GetPackage, spec_set=True, instance=True)
    use_case.read.return_value = a_package()
    return use_case


@pytest.fixture
def writer():
    use_case = create_autospec(UpdatePackage, spec_set=True, instance=True)
    use_case.execute.return_value = UpdatePackageResult(a_package(), None)
    return use_case


@pytest.fixture
def promoter():
    use_case = create_autospec(PromotePackage, spec_set=True, instance=True)
    use_case.execute.return_value = PromotePackageResult(
        a_frozen(), Transition(True, "promote", 3, 4, 1, None), None
    )
    return use_case


@pytest.fixture
def contexts():
    return []


@pytest.fixture
def client(reader, writer, promoter, contexts):
    app = create_app(Settings(_env_file=None))
    app.dependency_overrides[get_settings] = lambda: Settings(_env_file=None)

    def unit(use_case):
        @contextmanager
        def fake_unit(context):
            contexts.append(context)
            yield use_case

        return lambda: fake_unit

    app.dependency_overrides[preliminary_package_unit_of_work] = unit(reader)
    app.dependency_overrides[update_preliminary_package_unit_of_work] = unit(writer)
    app.dependency_overrides[promote_preliminary_package_unit_of_work] = unit(promoter)
    return TestClient(app)


class TestGet:
    def test_answers_200_with_the_contract(self, client):
        response = client.get(URL)

        assert response.status_code == 200
        body = response.json()
        assert set(body) == {
            "code",
            "phase",
            "frozen_version",
            "fields",
            "completeness",
            "permissions",
        }
        assert (body["code"], body["phase"], body["frozen_version"]) == (CODE, 3, None)
        assert body["fields"] == FIELDS
        assert body["completeness"] == {
            "missing": [],
            "alternatives_studied": True,
            "target_cost_set": True,
            "materiality_links_added": True,
            "client_approval_recorded": True,
            "complete": True,
        }
        assert body["permissions"] == {"can_edit": True, "can_promote": True}

    def test_an_empty_package_lists_what_is_missing(self, client, reader):
        reader.read.return_value = a_package(stored={}, promoter=True)

        body = client.get(URL).json()

        assert body["fields"] == {
            "alternatives": [],
            "target_cost": None,
            "materiality_links": [],
            "client_approval": None,
        }
        assert body["completeness"] == {
            "missing": [
                "Alternativas estudiadas",
                "Coste objetivo",
                "Materialidad e imágenes",
                "Aprobación del cliente",
            ],
            "alternatives_studied": False,
            "target_cost_set": False,
            "materiality_links_added": False,
            "client_approval_recorded": False,
            "complete": False,
        }
        assert body["permissions"] == {"can_edit": True, "can_promote": False}

    def test_the_context_reaches_the_use_case(self, client, reader, contexts):
        client.get(URL)

        reader.read.assert_called_once_with(contexts[0], CODE)

    def test_a_frozen_package_says_its_version(self, client, reader):
        reader.read.return_value = a_frozen()

        body = client.get(URL).json()

        assert (body["phase"], body["frozen_version"]) == (4, 1)
        assert body["fields"] == FIELDS
        assert body["permissions"] == {"can_edit": False, "can_promote": False}

    def test_unknown_project_is_404(self, client, reader):
        reader.read.side_effect = ProjectNotFound(CODE)

        response = client.get(URL)

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "project_not_found"

    def test_before_phase_3_is_404_package_not_found(self, client, reader):
        reader.read.side_effect = PackageNotFound()

        response = client.get(URL)

        assert response.status_code == 404
        assert response.json()["detail"] == {
            "code": "package_not_found",
            "message": PackageNotFound().message,
        }

    def test_the_messages_are_in_spanish(self):
        assert "anteproyecto" in PackageNotFound().message.lower()
        assert "fase 3" in PackageNotEditable().message


class TestPut:
    def test_answers_200_with_the_package(self, client, writer, contexts):
        response = client.put(URL, json={"fields": {"target_cost": 300000}})

        assert response.status_code == 200
        assert response.json()["permissions"] == {"can_edit": True, "can_promote": True}
        writer.execute.assert_called_once_with(contexts[0], CODE, {"target_cost": 300000})

    def test_the_fields_reach_the_domain_untouched(self, client, writer):
        fields = {
            "alternatives": ["  A (sample) ", ""],
            "materiality_links": ["https://example.test/a"],
            "client_approval": {"date": "2026-12-01"},
            "target_cost": "100",
        }

        client.put(URL, json={"fields": fields})

        assert writer.execute.call_args.args[2] == fields

    def test_a_missing_fields_key_reaches_the_domain_as_none(self, client, writer):
        client.put(URL, json={})

        assert writer.execute.call_args.args[2] is None

    def test_unknown_project_is_404(self, client, writer):
        writer.execute.side_effect = ProjectNotFound(CODE)

        response = client.put(URL, json={"fields": {"target_cost": 1}})

        assert response.status_code == 404
        assert response.json()["detail"]["code"] == "project_not_found"

    @pytest.mark.parametrize(
        ("error", "status", "code"),
        [
            (NoAuthority(3, EDITORS), 403, "no_authority"),
            (PackageNotEditable(), 409, "package_not_editable"),
            (UnknownPackageField("bogus"), 422, "unknown_field"),
            (InvalidPackageField("target_cost", "debe ser mayor que 0"), 422, "invalid_field"),
            (InvalidPackageRequest(), 422, "invalid_request"),
        ],
    )
    def test_business_errors(self, client, writer, error, status, code):
        writer.execute.return_value = UpdatePackageResult(None, error)

        response = client.put(URL, json={"fields": {"target_cost": 1}})

        assert response.status_code == status
        detail = response.json()["detail"]
        assert detail["code"] == code
        assert detail["message"] == error.message

    @pytest.mark.parametrize(
        "error",
        [UnknownPackageField("bogus"), InvalidPackageField("materiality_links", "x")],
    )
    def test_a_field_error_names_the_field(self, client, writer, error):
        writer.execute.return_value = UpdatePackageResult(None, error)

        assert client.put(URL, json={"fields": {}}).json()["detail"]["field"] == error.field

    def test_no_authority_lists_who_can_edit(self, client, writer):
        writer.execute.return_value = UpdatePackageResult(None, NoAuthority(3, EDITORS))

        detail = client.put(URL, json={"fields": {"target_cost": 1}}).json()["detail"]

        assert detail["allowed"] == EDITORS

    @pytest.mark.parametrize("body", ["[1]", '"x"', "null", "not json"])
    def test_a_body_that_is_not_an_object_is_422_invalid_request(self, client, body):
        response = client.put(URL, content=body, headers={"content-type": "application/json"})

        assert response.status_code == 422
        assert response.json()["detail"]["code"] == "invalid_request"


class TestPromote:
    def test_answers_200_with_the_contract(self, client, promoter, contexts):
        response = client.post(PROMOTE)

        assert response.status_code == 200
        body = response.json()
        assert set(body) == {
            "code",
            "action",
            "previous_phase",
            "current_phase",
            "frozen_version",
            "package",
        }
        assert (body["code"], body["action"]) == (CODE, "promote")
        assert (body["previous_phase"], body["current_phase"], body["frozen_version"]) == (3, 4, 1)
        assert body["package"]["frozen_version"] == 1
        assert body["package"]["phase"] == 4
        assert body["package"]["fields"] == FIELDS
        assert body["package"]["permissions"] == {"can_edit": False, "can_promote": False}
        promoter.execute.assert_called_once_with(contexts[0], CODE)

    def test_the_route_is_post_only(self, client):
        assert client.get(PROMOTE).status_code in (404, 405)
        assert client.put(PROMOTE, json={}).status_code == 405

    def test_unknown_project_is_404(self, client, promoter):
        promoter.execute.side_effect = ProjectNotFound(CODE)

        assert client.post(PROMOTE).status_code == 404

    @pytest.mark.parametrize(
        ("error", "status"),
        [
            (NoAuthority(3, ["Director de proyecto"]), 403),
            (PackageNotEditable(), 409),
            (IncompletePackage(["Coste objetivo"]), 422),
        ],
    )
    def test_returned_rejections(self, client, promoter, error, status):
        promoter.execute.return_value = PromotePackageResult(None, None, error)

        response = client.post(PROMOTE)

        assert response.status_code == status
        assert response.json()["detail"]["code"] == error.code

    def test_incomplete_lists_the_missing_points(self, client, promoter):
        missing = ["Coste objetivo", "Aprobación del cliente"]
        promoter.execute.return_value = PromotePackageResult(None, None, IncompletePackage(missing))

        detail = client.post(PROMOTE).json()["detail"]

        assert detail["code"] == "incomplete_deliverable"
        assert detail["missing"] == missing
        assert "faltan 2 requisitos" in detail["message"]

    def test_no_authority_says_only_the_project_director_promotes(self, client, promoter):
        promoter.execute.return_value = PromotePackageResult(
            None, None, NoAuthority(3, ["Director de proyecto"])
        )

        assert client.post(PROMOTE).json()["detail"]["allowed"] == ["Director de proyecto"]

    def test_a_rejection_of_the_promotion_service_maps_like_its_error(self, client, promoter):
        promoter.execute.side_effect = PromotionRejected(NoAuthority(3, ["Director de proyecto"]))

        response = client.post(PROMOTE)

        assert response.status_code == 403
        assert response.json()["detail"]["code"] == "no_authority"

    def test_any_other_promotion_service_rejection_is_422(self, client, promoter):
        promoter.execute.side_effect = PromotionRejected(NoNextPhase())

        assert client.post(PROMOTE).status_code == 422


class TestNoAiRoute:
    def test_only_get_put_and_promote_exist_under_the_package(self, client):
        # Read from the OpenAPI document: this FastAPI keeps included routers nested, so
        # `app.routes` does not list their paths (same approach as test_auth_modes).
        routes = {
            (method.upper(), path)
            for path, operations in client.app.openapi()["paths"].items()
            if path.startswith("/api/projects/{code}/preliminary-package")
            for method in operations
        }

        assert routes == {
            ("GET", "/api/projects/{code}/preliminary-package"),
            ("PUT", "/api/projects/{code}/preliminary-package"),
            ("POST", "/api/projects/{code}/preliminary-package/promote"),
        }

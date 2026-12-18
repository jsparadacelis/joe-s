from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.app.api.main import create_app
from backend.app.shared.config import Settings

SUPABASE = {"auth_mode": "supabase", "supabase_url": "https://sample.supabase.example"}


def _client(monkeypatch, *, k_service: str | None = None, **overrides) -> TestClient:
    monkeypatch.delenv("K_SERVICE", raising=False)
    if k_service is not None:
        monkeypatch.setenv("K_SERVICE", k_service)
    return TestClient(create_app(Settings(_env_file=None, **overrides)))


def _assert_disabled(client: TestClient) -> None:
    assert client.get("/docs").status_code == 404
    assert client.get("/redoc").status_code == 404
    assert client.get("/openapi.json").status_code == 404
    assert client.get("/api/health").status_code == 200


def test_openapi_endpoints_are_available_outside_production(monkeypatch):
    client = _client(monkeypatch, environment="development")

    assert client.get("/docs").status_code == 200
    assert client.get("/redoc").status_code == 200
    assert client.get("/openapi.json").status_code == 200
    assert client.get("/api/health").status_code == 200


@pytest.mark.parametrize("environment", ["production", "prod"])
def test_openapi_endpoints_are_disabled_in_production(monkeypatch, environment):
    _assert_disabled(_client(monkeypatch, environment=environment))


def test_openapi_endpoints_are_disabled_on_cloud_run_without_environment_variables(monkeypatch):
    _assert_disabled(_client(monkeypatch, k_service="rgb-api", **SUPABASE))


def test_openapi_endpoints_are_available_on_cloud_run_marked_as_staging(monkeypatch):
    client = _client(monkeypatch, k_service="rgb-api-staging", rgb_env="staging")

    assert client.get("/docs").status_code == 200
    assert client.get("/openapi.json").status_code == 200
    assert client.get("/api/health").status_code == 200


def test_a_production_environment_disables_openapi_on_cloud_run_even_with_staging_marker(
    monkeypatch,
):
    _assert_disabled(
        _client(
            monkeypatch,
            k_service="rgb-api-staging",
            rgb_env="staging",
            environment="production",
            **SUPABASE,
        )
    )


def test_a_production_rgb_env_disables_openapi_even_outside_cloud_run(monkeypatch):
    _assert_disabled(_client(monkeypatch, rgb_env="production", **SUPABASE))

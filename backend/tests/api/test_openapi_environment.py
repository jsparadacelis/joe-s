from fastapi.testclient import TestClient

from backend.app.api.main import create_app
from backend.app.shared.config import Settings


def test_openapi_endpoints_are_available_outside_production():
    client = TestClient(create_app(Settings(_env_file=None, environment="development")))

    assert client.get("/docs").status_code == 200
    assert client.get("/redoc").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_openapi_endpoints_are_disabled_in_production():
    client = TestClient(create_app(Settings(_env_file=None, environment="production")))

    assert client.get("/docs").status_code == 404
    assert client.get("/redoc").status_code == 404
    assert client.get("/openapi.json").status_code == 404
    assert client.get("/api/health").status_code == 200

import pytest
from pydantic import ValidationError

from backend.app.shared.config import Settings, openapi_enabled


def test_database_url_is_read_from_environment(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://u:p@localhost:5432/db")

    settings = Settings(_env_file=None)

    assert settings.database_url == "postgresql://u:p@localhost:5432/db"


def test_cors_origins_are_split_by_comma(monkeypatch):
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:3000,https://rgb.example")

    settings = Settings(_env_file=None)

    assert settings.cors_origins == ["http://localhost:3000", "https://rgb.example"]


def test_auth_mode_defaults_to_dev():
    settings = Settings(_env_file=None)

    assert (settings.auth_mode, settings.supabase_url, settings.environment) == (
        "dev",
        "",
        "development",
    )


def test_auth_variables_are_read_from_environment(monkeypatch):
    monkeypatch.setenv("AUTH_MODE", "supabase")
    monkeypatch.setenv("SUPABASE_URL", "https://sample-project.supabase.example")
    monkeypatch.setenv("ENVIRONMENT", "production")

    settings = Settings(_env_file=None)

    assert settings.auth_mode == "supabase"
    assert settings.supabase_url == "https://sample-project.supabase.example"
    assert settings.environment == "production"


def test_an_unknown_auth_mode_is_refused():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, auth_mode="open")


def test_supabase_mode_without_a_project_url_is_refused():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, auth_mode="supabase")


def test_supabase_mode_with_a_blank_project_url_is_refused():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, auth_mode="supabase", supabase_url="   ")


def test_the_staging_marker_is_empty_by_default(monkeypatch):
    monkeypatch.delenv("RGB_ENV", raising=False)

    assert Settings(_env_file=None).rgb_env == ""


def test_the_staging_marker_is_read_from_environment(monkeypatch):
    monkeypatch.setenv("RGB_ENV", "staging")

    assert Settings(_env_file=None).rgb_env == "staging"


def test_production_db_markers_are_split_by_comma(monkeypatch):
    monkeypatch.setenv("PRODUCTION_DB_MARKERS", " one , another , ")

    assert Settings(_env_file=None).production_db_markers == ["one", "another"]


def test_production_db_markers_are_empty_by_default(monkeypatch):
    monkeypatch.delenv("PRODUCTION_DB_MARKERS", raising=False)

    assert Settings(_env_file=None).production_db_markers == []


def test_connection_pool_is_off_by_default():
    assert Settings(_env_file=None).db_pool_max == 0


def test_connection_pool_size_is_read_from_environment(monkeypatch):
    monkeypatch.setenv("DB_POOL_MAX", "4")

    assert Settings(_env_file=None).db_pool_max == 4


def test_the_second_factor_is_required_by_default(monkeypatch):
    monkeypatch.delenv("MFA_REQUIRED", raising=False)

    assert Settings(_env_file=None).mfa_required is True


@pytest.mark.parametrize(
    ("value", "expected"), [("false", False), ("true", True), (" false ", False), (" true ", True)]
)
def test_the_second_factor_switch_is_read_from_environment(monkeypatch, value, expected):
    monkeypatch.setenv("MFA_REQUIRED", value)

    assert Settings(_env_file=None).mfa_required is expected


# Same values as the front (NEXT_PUBLIC_MFA_REQUIRED): only "true" or "false", so a value the
# API would read as off can never make the front fail.
@pytest.mark.parametrize(
    "value", ["maybe", "", "0", "1", "no", "off", "on", "yes", "FALSE", "True"]
)
def test_a_second_factor_switch_that_is_not_a_boolean_is_refused(monkeypatch, value):
    monkeypatch.setenv("MFA_REQUIRED", value)

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


# /docs, /redoc and /openapi.json are public only where they cannot expose a production service.
class TestOpenAPIEnabled:
    def test_a_local_server_enables_it_without_any_marker(self):
        assert openapi_enabled(Settings(_env_file=None), cloud_run=False) is True

    @pytest.mark.parametrize("environment", ["production", "PRODUCTION", "prod", " Prod "])
    def test_a_production_environment_disables_it_even_outside_cloud_run(self, environment):
        assert (
            openapi_enabled(Settings(_env_file=None, environment=environment), cloud_run=False)
            is False
        )

    @pytest.mark.parametrize("rgb_env", ["production", "PRODUCTION", "prod", " Prod "])
    def test_a_production_rgb_env_disables_it_outside_cloud_run(self, rgb_env):
        assert openapi_enabled(Settings(_env_file=None, rgb_env=rgb_env), cloud_run=False) is False

    @pytest.mark.parametrize("rgb_env", ["", "development", "dev", "test"])
    def test_cloud_run_without_the_staging_or_local_marker_disables_it(self, rgb_env):
        assert openapi_enabled(Settings(_env_file=None, rgb_env=rgb_env), cloud_run=True) is False

    @pytest.mark.parametrize("rgb_env", ["staging", "local", "STAGING", "Local"])
    def test_cloud_run_marked_as_staging_or_local_enables_it(self, rgb_env):
        assert openapi_enabled(Settings(_env_file=None, rgb_env=rgb_env), cloud_run=True) is True

    def test_a_production_environment_wins_over_the_staging_marker_on_cloud_run(self):
        settings = Settings(_env_file=None, environment="production", rgb_env="staging")

        assert openapi_enabled(settings, cloud_run=True) is False

    def test_a_production_rgb_env_wins_over_the_environment_on_cloud_run(self):
        settings = Settings(_env_file=None, environment="development", rgb_env="production")

        assert openapi_enabled(settings, cloud_run=True) is False

    def test_k_service_is_read_from_the_environment_when_not_passed(self, monkeypatch):
        monkeypatch.setenv("K_SERVICE", "rgb-api")

        assert openapi_enabled(Settings(_env_file=None, rgb_env="")) is False

    def test_without_k_service_a_local_server_keeps_it_enabled(self, monkeypatch):
        monkeypatch.delenv("K_SERVICE", raising=False)

        assert openapi_enabled(Settings(_env_file=None)) is True

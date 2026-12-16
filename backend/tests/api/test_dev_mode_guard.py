"""AUTH_MODE=dev must never run by accident on the public production API."""

import pytest

from backend.app.api.main import create_app
from backend.app.shared.config import Settings, UnsafeDevMode, assert_dev_mode_is_safe


def settings(**overrides) -> Settings:
    return Settings(_env_file=None, **overrides)


class TestDevModeGuard:
    @pytest.mark.parametrize("rgb_env", ["production", "PRODUCTION", "prod"])
    def test_refuses_a_production_rgb_env_even_outside_cloud_run(self, rgb_env):
        with pytest.raises(UnsafeDevMode):
            assert_dev_mode_is_safe(settings(rgb_env=rgb_env), cloud_run=False)

    @pytest.mark.parametrize("rgb_env", ["", "development", "dev", "test"])
    def test_refuses_cloud_run_without_the_staging_or_local_marker(self, rgb_env):
        with pytest.raises(UnsafeDevMode):
            assert_dev_mode_is_safe(settings(rgb_env=rgb_env), cloud_run=True)

    @pytest.mark.parametrize("rgb_env", ["staging", "local", "STAGING", "Local"])
    def test_accepts_cloud_run_with_the_staging_or_local_marker(self, rgb_env):
        assert_dev_mode_is_safe(settings(rgb_env=rgb_env), cloud_run=True)

    def test_a_local_development_server_still_works_without_the_marker(self):
        assert_dev_mode_is_safe(settings(), cloud_run=False)

    def test_the_explicit_local_marker_is_the_only_cloud_run_emergency_override(self):
        # Documented in docs/despliegue.md: production must opt in twice to run without auth.
        assert_dev_mode_is_safe(settings(environment="production", rgb_env="local"), cloud_run=True)

    def test_supabase_mode_is_not_checked(self):
        assert_dev_mode_is_safe(
            settings(auth_mode="supabase", supabase_url="https://sample.supabase.example"),
            cloud_run=True,
        )

    def test_k_service_is_read_from_the_environment_when_not_passed(self, monkeypatch):
        monkeypatch.setenv("K_SERVICE", "rgb-api-staging")
        monkeypatch.setenv("RGB_ENV", "")

        with pytest.raises(UnsafeDevMode):
            assert_dev_mode_is_safe(settings())

    def test_create_app_refuses_an_unsafe_dev_server(self, monkeypatch):
        monkeypatch.setenv("K_SERVICE", "rgb-api")
        monkeypatch.setenv("RGB_ENV", "")

        with pytest.raises(UnsafeDevMode):
            create_app(settings())

    def test_create_app_accepts_a_staging_dev_server(self, monkeypatch):
        monkeypatch.setenv("K_SERVICE", "rgb-api-staging")
        monkeypatch.setenv("RGB_ENV", "staging")

        app = create_app(settings())

        assert app.title == "RGB Proyectos"

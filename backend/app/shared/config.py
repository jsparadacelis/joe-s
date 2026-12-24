"""Backend configuration read from the environment."""

from __future__ import annotations

import os
from typing import Annotated, Literal

from pydantic import SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# Explicit environment marker for staging-only operations and for the dev-mode guard.
STAGING_ENV = "staging"
PRODUCTION_ENVIRONMENTS = frozenset({"production", "prod"})
# Values of RGB_ENV that allow AUTH_MODE=dev on a public Cloud Run service.
SAFE_DEV_CLOUD_ENVIRONMENTS = frozenset({"staging", "local"})


class UnsafeDevMode(RuntimeError):
    """AUTH_MODE=dev was configured in a place where it could expose a public API."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql://rgb:rgb@localhost:54329/rgb"
    # Maximum connections kept open per process; 0 opens one connection per transaction.
    db_pool_max: int = 0
    # Fictitious context until authentication exists (RGB-2).
    dev_study_id: str = "00000000-0000-0000-0000-00000000e001"
    dev_user_id: str = "sample-user"
    dev_role: str = "partner"
    dev_qualifications: Annotated[list[str], NoDecode] = []
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:3000"]
    # `dev`: every request runs as the fictitious context above. `supabase`: every business
    # route requires a Supabase Auth access token (RGB-2).
    auth_mode: Literal["dev", "supabase"] = "dev"
    supabase_url: str = ""
    environment: str = "development"
    # Explicit marker for staging: the seed, the reset and the dev-mode guard require it.
    rgb_env: str = ""
    # Identifiers that always mean the production database (comma-separated).
    production_db_markers: Annotated[list[str], NoDecode] = []
    # Second factor for the roles that need it (RGB-58). `false` lets them in with Google alone.
    mfa_required: bool = True
    # Weekly report (RGB-42). Without a key everything else works and generating says so.
    anthropic_api_key: SecretStr = SecretStr("")
    weekly_report_model: str = "claude-opus-5-6"

    @model_validator(mode="after")
    def _supabase_mode_needs_a_project_url(self):
        if self.auth_mode == "supabase" and not self.supabase_url.strip():
            raise ValueError("AUTH_MODE=supabase requiere SUPABASE_URL")
        return self

    @field_validator("mfa_required", mode="before")
    @classmethod
    def _only_true_or_false(cls, value):
        # Same values the front accepts for NEXT_PUBLIC_MFA_REQUIRED, so both sides never disagree.
        if isinstance(value, str):
            text = value.strip()
            if text not in ("true", "false"):
                raise ValueError('MFA_REQUIRED debe ser "true" o "false"')
            return text == "true"
        return value

    @field_validator("cors_origins", "dev_qualifications", "production_db_markers", mode="before")
    @classmethod
    def _split_origins(cls, value):
        if isinstance(value, str):
            return [o.strip() for o in value.split(",") if o.strip()]
        return value


def assert_dev_mode_is_safe(settings: Settings, *, cloud_run: bool | None = None) -> None:
    """Refuse AUTH_MODE=dev where it could expose a public API.

    `RGB_ENV=production` is refused always. On Cloud Run (`K_SERVICE` is set by the platform) dev
    is only allowed when the service is explicitly marked as staging or local, so the production
    service cannot be left in dev by accident. A development laptop has no `K_SERVICE`, so local
    work is unchanged.
    """
    if settings.auth_mode != "dev":
        return
    rgb_env = settings.rgb_env.strip().lower()
    if rgb_env in PRODUCTION_ENVIRONMENTS:
        raise UnsafeDevMode("AUTH_MODE=dev no puede arrancar con RGB_ENV=production.")
    if cloud_run is None:
        cloud_run = bool(os.environ.get("K_SERVICE", "").strip())
    if cloud_run and rgb_env not in SAFE_DEV_CLOUD_ENVIRONMENTS:
        raise UnsafeDevMode("AUTH_MODE=dev en Cloud Run exige RGB_ENV=staging o RGB_ENV=local.")


def openapi_enabled(settings: Settings, *, cloud_run: bool | None = None) -> bool:
    """Whether `/docs`, `/redoc` and `/openapi.json` are served.

    Never when `RGB_ENV` or `ENVIRONMENT` says production. Outside Cloud Run (no `K_SERVICE`)
    they stay available for local work; on Cloud Run they are only served when the service is
    explicitly marked as staging or local, so the production service cannot expose them by
    accident (it does not define `ENVIRONMENT`).
    """
    rgb_env = settings.rgb_env.strip().lower()
    environment = settings.environment.strip().lower()
    if rgb_env in PRODUCTION_ENVIRONMENTS or environment in PRODUCTION_ENVIRONMENTS:
        return False
    if cloud_run is None:
        cloud_run = bool(os.environ.get("K_SERVICE", "").strip())
    if cloud_run:
        return rgb_env in SAFE_DEV_CLOUD_ENVIRONMENTS
    return True

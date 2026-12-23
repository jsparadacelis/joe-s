"""Entry point of the end-to-end suite (RGB-46). It lives under `tests/` on purpose: nothing here
ships with the API.

It wraps the real application (`create_app`) and changes three things, only in this process:

* every external service (Catastro, INSPIRE WFS, Open-Meteo, PVGIS, IDEE WCS) answers with a
  response recorded in `backend/tests/external_data`; any other request fails and is listed in
  `GET /__e2e__/unmatched`, so nothing reaches the internet;
* `POST /__e2e__/identity` sets who every request runs as (`AUTH_MODE=dev` has a single user per
  process), the Next.js server included;
* `GET /__e2e__/audit` reads `audit_events` so a test can check rejections.

It refuses to start in production, on Cloud Run, with real authentication or against a database
that is not local. Run it with `uvicorn backend.tests.e2e.app:create_e2e_app --factory`.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any

import httpx
from fastapi import FastAPI
from pydantic import BaseModel

from backend.app.api.dependencies import (
    cadastre_gateway,
    elevation_gateway,
    get_settings,
    plot_gateway,
    pv_gateway,
    relief_gateway,
)
from backend.app.api.main import create_app
from backend.app.external_data.infrastructure.http_cadastre_gateway import (
    CPMRC_PATH,
    DNPRC_PATH,
    HttpCadastreGateway,
)
from backend.app.external_data.infrastructure.http_elevation_gateway import HttpElevationGateway
from backend.app.external_data.infrastructure.http_plot_gateway import HttpPlotGateway
from backend.app.external_data.infrastructure.http_pv_gateway import HttpPvGateway
from backend.app.external_data.infrastructure.http_relief_gateway import (
    COVERAGE,
    HttpReliefGateway,
)
from backend.app.shared.config import PRODUCTION_ENVIRONMENTS, Settings
from backend.app.shared.db import study_transaction
from backend.app.study.domain.context import Qualification, RequestContext, Role
from backend.tests.external_data.infrastructure.recorded import fixture

LOCAL_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})
XML = {"content-type": "text/xml; charset=utf-8"}
WFS_XML = {"content-type": "text/xml; charset=ISO-8859-1"}
JSON = {"content-type": "application/json; charset=utf-8"}
ASC = {"content-type": "application/asc"}


class E2eEnvironmentRefused(RuntimeError):
    """The end-to-end entry point was started where it must never run."""


def assert_e2e_environment(settings: Settings, environ: Mapping[str, str]) -> None:
    for value in (settings.environment, settings.rgb_env):
        if value.strip().lower() in PRODUCTION_ENVIRONMENTS:
            raise E2eEnvironmentRefused("The end-to-end app refuses a production environment.")
    if environ.get("K_SERVICE", "").strip():
        raise E2eEnvironmentRefused("The end-to-end app refuses to run on Cloud Run.")
    if settings.auth_mode != "dev":
        raise E2eEnvironmentRefused("The end-to-end app only runs with AUTH_MODE=dev.")
    host = httpx.URL(settings.database_url.replace("postgresql://", "http://", 1)).host
    if host not in LOCAL_HOSTS:
        raise E2eEnvironmentRefused("The end-to-end app only runs against a local database.")


class ExternalServices:
    """The five external gateways wired to one `httpx.MockTransport` of recorded responses."""

    def __init__(self) -> None:
        self.unmatched: list[httpx.Request] = []
        self.transport = httpx.MockTransport(self._answer)
        self.cadastre = HttpCadastreGateway(transport=self.transport)
        self.plot = HttpPlotGateway(transport=self.transport)
        self.elevation = HttpElevationGateway(transport=self.transport)
        self.pv = HttpPvGateway(transport=self.transport)
        self.relief = HttpReliefGateway(transport=self.transport)

    def _answer(self, request: httpx.Request) -> httpx.Response:
        recorded = self._recorded(request)
        if recorded is None:
            self.unmatched.append(request)
            raise httpx.ConnectError(
                "No recorded response: the test app never calls out", request=request
            )
        return recorded

    @staticmethod
    def _recorded(request: httpx.Request) -> httpx.Response | None:
        url = request.url
        path = url.path.rstrip("/")
        if request.method != "GET":
            return None
        if url.host == "ovc.catastro.meh.es":
            if path.endswith(DNPRC_PATH):
                return httpx.Response(200, content=fixture("dnprc_ok.xml"), headers=XML)
            if path.endswith(CPMRC_PATH):
                return httpx.Response(200, content=fixture("cpmrc_ok.xml"), headers=XML)
            if path == "/INSPIRE/wfsCP.aspx":
                return httpx.Response(200, content=fixture("wfs_parcel_ok.xml"), headers=WFS_XML)
        if url.host == "api.open-meteo.com" and path == "/v1/elevation":
            return httpx.Response(200, content=fixture("open_meteo_ok.json"), headers=JSON)
        if url.host == "re.jrc.ec.europa.eu" and path == "/api/v5_2/PVcalc":
            return httpx.Response(200, content=fixture("pvgis_ok.json"), headers=JSON)
        if (
            url.host == "servicios.idee.es"
            and path == "/wcs-inspire/mdt"
            and url.params.get("COVERAGE") == COVERAGE
        ):
            return httpx.Response(200, content=fixture("wcs_arcgrid_ok.asc"), headers=ASC)
        return None


class Identity(BaseModel):
    user_id: str
    role: Role
    qualifications: list[Qualification] = []


def create_e2e_app(
    settings: Settings | None = None, environ: Mapping[str, str] | None = None
) -> FastAPI:
    settings = settings or Settings()
    assert_e2e_environment(settings, os.environ if environ is None else environ)
    app = create_app(settings)
    services = ExternalServices()

    # `get_settings` is cached and read by every route: one shared, mutable instance is what
    # lets the identity endpoint change who the next request is.
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[cadastre_gateway] = lambda: services.cadastre
    app.dependency_overrides[plot_gateway] = lambda: services.plot
    app.dependency_overrides[elevation_gateway] = lambda: services.elevation
    app.dependency_overrides[pv_gateway] = lambda: services.pv
    app.dependency_overrides[relief_gateway] = lambda: services.relief

    @app.post("/__e2e__/identity")
    def set_identity(identity: Identity) -> dict[str, Any]:
        settings.dev_user_id = identity.user_id
        settings.dev_role = identity.role.value
        settings.dev_qualifications = [q.value for q in identity.qualifications]
        return {
            "user_id": settings.dev_user_id,
            "role": settings.dev_role,
            "qualifications": settings.dev_qualifications,
        }

    @app.get("/__e2e__/audit")
    def audit(entity_id: str | None = None, entity: str | None = None) -> list[dict[str, Any]]:
        context = RequestContext(settings.dev_study_id, "e2e-audit-reader", Role.PARTNER)
        with study_transaction(settings.database_url, context) as conn:
            rows = conn.execute(
                "SELECT id, user_id, entity, entity_id, action, version, outcome, created_at, "
                "old_value, new_value FROM audit_events "
                "WHERE (%(entity_id)s::text IS NULL OR entity_id = %(entity_id)s) "
                "AND (%(entity)s::text IS NULL OR entity = %(entity)s) ORDER BY id",
                {"entity_id": entity_id, "entity": entity},
            ).fetchall()
        names = (
            "id user_id entity entity_id action version outcome created_at old_value new_value"
        ).split()
        return [
            {
                n: (v.isoformat() if n == "created_at" else v)
                for n, v in zip(names, row, strict=True)
            }
            for row in rows
        ]

    @app.get("/__e2e__/unmatched")
    def unmatched() -> list[str]:
        return [f"{r.method} {r.url}" for r in services.unmatched]

    return app

"""The test-only entry point of the end-to-end suite (RGB-46): guards, identity, simulated
external services and the audit read-out. None of it exists in `backend/app`."""

import httpx
import psycopg
import pytest
from fastapi.testclient import TestClient

from backend.app.audit.domain.event import AuditEvent, Outcome
from backend.app.audit.infrastructure.postgres_audit_log import PostgresAuditLog
from backend.app.external_data.domain.errors import CadastreUnavailable
from backend.app.external_data.domain.relief import ReliefWindow
from backend.app.shared.config import Settings
from backend.app.shared.db import study_transaction
from backend.app.study.domain.context import RequestContext, Role
from backend.tests.e2e.app import (
    E2eEnvironmentRefused,
    ExternalServices,
    assert_e2e_environment,
    create_e2e_app,
)
from backend.tests.external_data.domain.test_cadastral_property import REFERENCE

LOCAL_URL = "postgresql://rgb:rgb@localhost:54329/rgb_e2e_sample"
STUDY = "11111111-1111-1111-1111-111111111111"


def settings(**overrides) -> Settings:
    values = {"database_url": LOCAL_URL, "environment": "testing"} | overrides
    return Settings(_env_file=None, **values)


class TestEnvironmentGuards:
    def test_accepts_a_local_testing_environment(self):
        assert_e2e_environment(settings(), environ={})

    @pytest.mark.parametrize("name", ["environment", "rgb_env"])
    @pytest.mark.parametrize("value", ["production", "PROD"])
    def test_refuses_a_production_environment(self, name, value):
        with pytest.raises(E2eEnvironmentRefused):
            assert_e2e_environment(settings(**{name: value}), environ={})

    def test_refuses_to_run_on_cloud_run(self):
        with pytest.raises(E2eEnvironmentRefused):
            assert_e2e_environment(settings(), environ={"K_SERVICE": "rgb-api"})

    def test_refuses_real_authentication(self):
        with pytest.raises(E2eEnvironmentRefused):
            assert_e2e_environment(
                settings(auth_mode="supabase", supabase_url="https://sample.supabase.example"),
                environ={},
            )

    def test_refuses_a_database_that_is_not_local(self):
        with pytest.raises(E2eEnvironmentRefused):
            assert_e2e_environment(
                settings(database_url="postgresql://user:secret@db.sample.example:5432/rgb"),
                environ={},
            )

    def test_the_app_is_not_built_in_production(self):
        with pytest.raises(E2eEnvironmentRefused):
            create_e2e_app(settings(environment="production"), environ={})


class TestIdentity:
    @pytest.fixture
    def client(self):
        return TestClient(create_e2e_app(settings(), environ={}))

    def test_it_starts_as_the_configured_user(self, client):
        assert client.get("/api/me").json() == {"role": "partner", "qualifications": []}

    def test_the_identity_endpoint_changes_who_every_request_is(self, client):
        answer = client.post(
            "/__e2e__/identity",
            json={
                "user_id": "e2e-director",
                "role": "project_director",
                "qualifications": ["sponsor"],
            },
        )

        assert answer.status_code == 200
        assert client.get("/api/me").json() == {
            "role": "project_director",
            "qualifications": ["sponsor"],
        }

    def test_an_unknown_role_is_refused_and_the_identity_stays(self, client):
        answer = client.post(
            "/__e2e__/identity", json={"user_id": "x", "role": "emperor", "qualifications": []}
        )

        assert answer.status_code == 422
        assert client.get("/api/me").json()["role"] == "partner"


class TestSimulatedExternalServices:
    def test_every_service_answers_with_its_recorded_response(self):
        services = ExternalServices()

        found = services.cadastre.fetch(REFERENCE)
        plot = services.plot.fetch("4714805BC6841S")
        elevations = services.elevation.fetch([(0.0394, 38.6402)])
        relief = services.relief.fetch(_plot_window())
        pv = services.pv.fetch(_pv_location())

        assert found.reference == REFERENCE
        assert plot.reference == "4714805BC6841S"
        assert elevations == [45.0]
        assert (relief.ncols, relief.nrows) == (25, 27)
        assert relief.values[0] == 36.752
        assert pv.annual_kwh_per_kwp == pytest.approx(1617.61)
        assert services.unmatched == []

    def test_a_request_nobody_recorded_fails_and_is_reported_not_sent(self):
        services = ExternalServices()
        client = httpx.Client(transport=services.transport)

        with pytest.raises(httpx.ConnectError):
            client.get("https://example.com/not-recorded")
        with pytest.raises(CadastreUnavailable):
            services.cadastre._get("OVCWcfCallejero/Unknown", {})

        # The Catastro gateway retries once, so the same request is listed twice.
        assert {r.url.host for r in services.unmatched} == {"example.com", "ovc.catastro.meh.es"}


def _pv_location():
    from backend.app.external_data.domain.pv import PvLocation

    return PvLocation(38.640, 0.039)


def _plot_window():
    # The window of the test plot with margin 25 and side 300 (the recorded 25 x 27 grid).
    return ReliefWindow(0.03866314, 38.63959584, 0.04014612, 38.64081273, 125.0, 131.18)


class TestAuditReadOut:
    @pytest.fixture
    def app_and_url(self, schema_url):
        url, _ = schema_url
        with psycopg.connect(url, autocommit=True) as admin:
            admin.execute("INSERT INTO studies (id, name) VALUES (%s, 'A (sample)')", (STUDY,))
        app = create_e2e_app(settings(database_url=url, dev_study_id=STUDY), environ={})
        return app, url

    def test_it_lists_the_audit_events_of_an_entity_with_their_outcome(self, app_and_url):
        app, url = app_and_url
        context = RequestContext(STUDY, "e2e-architect", Role.ARCHITECT)
        with study_transaction(url, context) as conn:
            PostgresAuditLog(conn).record(
                AuditEvent(
                    STUDY, "e2e-architect", "project", "PRY-1", "promote", outcome=Outcome.REJECTED
                )
            )
            PostgresAuditLog(conn).record(
                AuditEvent(STUDY, "e2e-partner", "project", "PRY-2", "promote", version=1)
            )

        answer = TestClient(app).get("/__e2e__/audit", params={"entity_id": "PRY-1"})

        assert answer.status_code == 200
        (event,) = answer.json()
        assert (event["user_id"], event["action"], event["outcome"]) == (
            "e2e-architect",
            "promote",
            "rejected",
        )

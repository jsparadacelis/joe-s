"""RGB-58 · the second factor switch through the real wiring on Postgres: nothing but the settings
and the token keys is replaced, so both places that build `Authenticate` are exercised."""

import psycopg
import pytest
from fastapi.testclient import TestClient

from backend.app.api.dependencies import get_settings, token_verifier
from backend.app.api.main import create_app
from backend.app.shared.migrate import MIGRATIONS_DIR, apply_migrations
from backend.tests.api.auth_support import PAIR, real_verifier, supabase_settings
from backend.tests.study.infrastructure.jwt_helpers import claims, sign

pytestmark = pytest.mark.integration

STUDY = "11111111-1111-1111-1111-111111111111"
ANA = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
BEA = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"

# `authenticated_unit` (one transaction, RGB-55) and `request_context` (every other route).
ONE_TRANSACTION = "/api/projects/P-1"
REQUEST_CONTEXT = "/api/portfolio"
both_routes = pytest.mark.parametrize("path", [ONE_TRANSACTION, REQUEST_CONTEXT])


@pytest.fixture
def url(schema_url):
    url, _ = schema_url
    apply_migrations(url, MIGRATIONS_DIR)
    with psycopg.connect(url, autocommit=True) as admin:
        admin.execute("INSERT INTO studies (id, name) VALUES (%s, 'A (sample)')", (STUDY,))
        admin.execute(
            "INSERT INTO study_members (study_id, email, role, status, user_id, invited_by) "
            "VALUES (%s, 'ana@example.com', 'partner', 'active', %s, 'bootstrap'), "
            "(%s, 'bea@example.com', 'partner', 'invited', NULL, 'bootstrap'), "
            "(%s, 'cris@example.com', 'partner', 'revoked', NULL, 'bootstrap')",
            (STUDY, ANA, STUDY, STUDY),
        )
        admin.execute(
            "INSERT INTO projects (study_id, code, name, current_phase) "
            "VALUES (%s, 'P-1', 'P-1 (sample)', 0)",
            (STUDY,),
        )
    return url


def get(url, path, email="ana@example.com", sub=ANA, token=None, **settings):
    configured = supabase_settings(database_url=url, **settings)
    app = create_app(configured)
    app.dependency_overrides[get_settings] = lambda: configured
    app.dependency_overrides[token_verifier] = real_verifier
    signed = sign(PAIR, claims(email=email, sub=sub, **{"aal": "aal1", **(token or {})}))
    return TestClient(app).get(path, headers={"Authorization": f"Bearer {signed}"})


def bea(url):
    with psycopg.connect(url) as admin:
        member = admin.execute(
            "SELECT status, user_id FROM study_members WHERE email = 'bea@example.com'"
        ).fetchone()
        events = admin.execute("SELECT user_id, action FROM audit_events").fetchall()
    return member, events


@both_routes
class TestSwitchedOn:
    @pytest.mark.parametrize("settings", [{}, {"mfa_required": True}], ids=["default", "explicit"])
    def test_a_partner_with_aal1_is_rejected(self, url, path, settings):
        response = get(url, path, **settings)

        assert response.status_code == 403
        assert response.json()["detail"]["code"] == "mfa_required"

    def test_a_rejected_first_sign_in_activates_nothing(self, url, path):
        response = get(url, path, email="bea@example.com", sub=BEA, mfa_required=True)

        assert response.json()["detail"]["code"] == "mfa_required"
        assert bea(url) == (("invited", None), [])


@both_routes
class TestSwitchedOff:
    @pytest.mark.parametrize("aal", ["aal1", "aal2"])
    def test_a_partner_enters(self, url, path, aal):
        response = get(url, path, token={"aal": aal}, mfa_required=False)

        assert response.status_code == 200

    def test_the_first_sign_in_of_a_partner_is_activated_and_audited(self, url, path):
        response = get(url, path, email="bea@example.com", sub=BEA, mfa_required=False)

        assert response.status_code == 200
        assert bea(url) == (("active", BEA), [(BEA, "activate")])

    @pytest.mark.parametrize(
        ("email", "token", "code"),
        [
            ("eve@example.com", {}, "not_invited"),
            ("cris@example.com", {}, "member_revoked"),
            (
                "ana@example.com",
                {"user_metadata": {"email_verified": False}},
                "email_not_verified",
            ),
        ],
    )
    def test_who_may_not_enter_is_still_rejected(self, url, path, email, token, code):
        response = get(url, path, email=email, token=token, mfa_required=False)

        assert response.status_code == 403
        assert response.json()["detail"]["code"] == code


@both_routes
def test_the_switch_reaches_the_routes_from_the_environment_variable(url, path, monkeypatch):
    monkeypatch.setenv("MFA_REQUIRED", "false")

    assert get(url, path).status_code == 200

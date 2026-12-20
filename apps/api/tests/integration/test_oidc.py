"""OIDC sign-in, server sessions and logout against an in-process provider."""

from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import join_organization
from tests.oidc_fake import CLIENT_ID, CLIENT_SECRET, ISSUER, FakeProvider

from skillforge import identity
from skillforge.config import get_settings
from skillforge.db import get_migration_engine

REDIRECT_URI = "http://testserver/api/v1/auth/callback"
SUBJECT = "4f1d6c1e-0000-4000-8000-000000000001"


@pytest.fixture
def fake(monkeypatch):
    provider = FakeProvider()
    monkeypatch.setattr(identity, "http_client", provider.client_factory())
    monkeypatch.setenv("OIDC_ISSUER_URL", ISSUER)
    monkeypatch.setenv("OIDC_CLIENT_ID", CLIENT_ID)
    monkeypatch.setenv("OIDC_CLIENT_SECRET", CLIENT_SECRET)
    monkeypatch.setenv("OIDC_REDIRECT_URI", REDIRECT_URI)
    get_settings.cache_clear()
    identity.reset_provider()
    with get_migration_engine().begin() as connection:
        # issuer and subject are immutable, so the fixture binds a new user row instead of rewriting identity.
        previous = connection.execute(text("SELECT id, display_name FROM users WHERE email = 'recruiter@acme.test'")).mappings().one()
        replacement = connection.execute(text("SELECT gen_random_uuid()")).scalar_one()
        connection.execute(
            text(
                """
                INSERT INTO users (id, issuer, subject, email, display_name)
                VALUES (:id, :issuer, :subject, 'recruiter@acme.test', :display_name)
                """
            ),
            {"id": replacement, "issuer": ISSUER, "subject": SUBJECT, "display_name": previous["display_name"]},
        )
        connection.execute(
            text("UPDATE organization_memberships SET user_id = :new WHERE user_id = :old"),
            {"new": replacement, "old": previous["id"]},
        )
        connection.execute(
            text("UPDATE sessions SET user_id = :new WHERE user_id = :old"),
            {"new": replacement, "old": previous["id"]},
        )
        connection.execute(
            text("UPDATE users SET email = NULL WHERE id = :id"),
            {"id": previous["id"]},
        )
    yield provider
    get_settings.cache_clear()
    identity.reset_provider()


def _start(client: TestClient, return_to: str = "/") -> dict[str, str]:
    response = client.get("/api/v1/auth/login", params={"returnTo": return_to}, follow_redirects=False)
    assert response.status_code == 302, response.text
    location = urlsplit(response.headers["location"])
    assert location.geturl().startswith(ISSUER + "/protocol/openid-connect/auth")
    return {key: values[0] for key, values in parse_qs(location.query).items()}


def _sign_in(client: TestClient, fake: FakeProvider, subject: str = SUBJECT, return_to: str = "/"):
    params = _start(client, return_to)
    code = fake.authorize(subject=subject, nonce=params["nonce"], challenge=params["code_challenge"], redirect_uri=params["redirect_uri"], name="Rick R.")
    return client.get("/api/v1/auth/callback", params={"code": code, "state": params["state"]}, follow_redirects=False), params


def _login_error(response) -> str | None:
    assert response.status_code == 302
    location = urlsplit(response.headers["location"])
    error = parse_qs(location.query).get("login_error", [None])[0]
    if error is not None:
        assert location.path == "/sign-in"
    return error


def test_login_redirect_uses_pkce_state_and_nonce(client: TestClient, fake: FakeProvider) -> None:
    params = _start(client)
    assert params["code_challenge_method"] == "S256"
    assert params["response_type"] == "code" and params["client_id"] == CLIENT_ID
    assert params["redirect_uri"] == REDIRECT_URI
    assert len(params["state"]) >= 32 and len(params["nonce"]) >= 32
    with get_migration_engine().connect() as connection:
        stored = connection.execute(text("SELECT state_hash FROM oidc_login_requests")).scalars().all()
    assert stored and params["state"] not in stored


def test_successful_login_sets_only_a_server_session(client: TestClient, fake: FakeProvider) -> None:
    response, _ = _sign_in(client, fake, return_to="/exam/invite")
    assert response.headers["location"] == "/exam/invite"
    cookies = response.headers.get_list("set-cookie")
    session_cookie = next(c for c in cookies if c.startswith("sf_session="))
    assert "HttpOnly" in session_cookie and "samesite=lax" in session_cookie.lower()
    assert "Secure" not in session_cookie  # local HTTP only; Secure outside local is covered below
    assert not any(marker in " ".join(cookies) for marker in ("eyJ", "opaque-access"))
    raw = session_cookie.split(";", 1)[0].split("=", 1)[1]
    with get_migration_engine().connect() as connection:
        hashes = connection.execute(text("SELECT token_hash FROM sessions")).scalars().all()
    assert raw not in hashes
    me = client.get("/api/v1/me")
    assert me.status_code == 200, me.text
    assert me.json()["email"] == "recruiter@acme.test"
    assert me.json()["displayName"] == "Rick R."
    assert "assessments.invite" in me.json()["permissions"]


def test_sign_in_with_two_memberships_leaves_the_choice_to_the_user(client: TestClient, fake: FakeProvider) -> None:
    globex = join_organization("recruiter@acme.test", "globex", "interviewer")
    response, _ = _sign_in(client, fake)
    assert response.status_code == 302
    assert _login_error(response) is None
    me = client.get("/api/v1/me").json()
    assert me["activeOrganization"] is None
    assert [m["slug"] for m in me["memberships"]] == ["acme", "globex"]
    client.headers["x-csrf-token"] = client.cookies["sf_csrf"]
    chosen = client.post("/api/v1/me/organization", json={"organizationId": globex})
    assert chosen.status_code == 200, chosen.text
    assert client.get("/api/v1/me").json()["activeOrganization"]["roles"] == ["interviewer"]


def test_session_cookie_is_secure_outside_local(client: TestClient, fake: FakeProvider, monkeypatch) -> None:
    monkeypatch.setenv("SKILLFORGE_ENV", "staging")
    get_settings.cache_clear()
    response, _ = _sign_in(client, fake)
    session_cookie = next(c for c in response.headers.get_list("set-cookie") if c.startswith("sf_session="))
    assert "Secure" in session_cookie


def test_state_is_single_use(client: TestClient, fake: FakeProvider) -> None:
    params = _start(client)
    code = fake.authorize(subject=SUBJECT, nonce=params["nonce"], challenge=params["code_challenge"], redirect_uri=params["redirect_uri"])
    first = client.get("/api/v1/auth/callback", params={"code": code, "state": params["state"]}, follow_redirects=False)
    assert _login_error(first) is None
    client.cookies.clear()
    replay = client.get("/api/v1/auth/callback", params={"code": code, "state": params["state"]}, follow_redirects=False)
    assert _login_error(replay) == "expired"
    assert not any(c.startswith("sf_session=") for c in replay.headers.get_list("set-cookie"))


@pytest.mark.parametrize(
    ("change", "error"),
    [
        ("unknown_state", "expired"),
        ("expired_state", "expired"),
        ("wrong_nonce", "invalid_token"),
        ("unknown_user", "no_account"),
        ("bad_verifier", "token_exchange_failed"),
    ],
)
def test_callback_failures_issue_no_session(client: TestClient, fake: FakeProvider, change: str, error: str) -> None:
    params = _start(client)
    subject = "not-provisioned" if change == "unknown_user" else SUBJECT
    challenge = "wrong" if change == "bad_verifier" else params["code_challenge"]
    code = fake.authorize(subject=subject, nonce=params["nonce"], challenge=challenge, redirect_uri=params["redirect_uri"])
    if change == "wrong_nonce":
        fake.overrides["nonce"] = "attacker"
    if change == "expired_state":
        with get_migration_engine().begin() as connection:
            connection.execute(text("UPDATE oidc_login_requests SET expires_at = now() - interval '1 minute'"))
    state = "forged" if change == "unknown_state" else params["state"]
    response = client.get("/api/v1/auth/callback", params={"code": code, "state": state}, follow_redirects=False)
    assert _login_error(response) == error
    assert not any(c.startswith("sf_session=") for c in response.headers.get_list("set-cookie"))
    assert client.get("/api/v1/me").status_code == 401


def test_provider_error_and_cancel_are_reported(client: TestClient, fake: FakeProvider) -> None:
    cancelled = client.get("/api/v1/auth/callback", params={"error": "access_denied", "state": "x"}, follow_redirects=False)
    assert _login_error(cancelled) == "cancelled"
    other = client.get("/api/v1/auth/callback", params={"error": "<script>", "state": "x"}, follow_redirects=False)
    assert _login_error(other) == "provider_error"


def test_open_redirect_is_refused(client: TestClient, fake: FakeProvider) -> None:
    response, _ = _sign_in(client, fake, return_to="//evil.test/")
    assert response.headers["location"] == "/"


def test_logout_revokes_the_session(client: TestClient, fake: FakeProvider) -> None:
    response, _ = _sign_in(client, fake)
    csrf = next(c for c in response.headers.get_list("set-cookie") if c.startswith("sf_csrf=")).split(";", 1)[0].split("=", 1)[1]
    old_session = client.cookies.get("sf_session")
    out = client.post("/api/v1/auth/logout", headers={"x-csrf-token": csrf})
    assert out.status_code == 200, out.text
    assert out.json()["logoutUrl"].startswith(ISSUER + "/protocol/openid-connect/logout?client_id=" + CLIENT_ID)
    client.cookies.clear()
    client.cookies.set("sf_session", old_session)
    assert client.get("/api/v1/me").status_code == 401


def test_missing_session_is_401(client: TestClient) -> None:
    response = client.get("/api/v1/me")
    assert response.status_code == 401
    assert response.json()["type"] == "urn:skillforge:problem:unauthenticated"


def test_dev_login_is_off_unless_enabled(client: TestClient, monkeypatch) -> None:
    monkeypatch.setenv("SKILLFORGE_DEV_LOGIN", "false")
    get_settings.cache_clear()
    try:
        assert client.post("/api/v1/auth/dev-login", json={"email": "admin@acme.test"}).status_code == 404
    finally:
        get_settings.cache_clear()


def test_login_is_404_when_not_configured(client: TestClient, monkeypatch) -> None:
    monkeypatch.delenv("OIDC_ISSUER_URL", raising=False)
    get_settings.cache_clear()
    identity.reset_provider()
    assert client.get("/api/v1/auth/login", follow_redirects=False).status_code == 404


PLATFORM_SUBJECT = "4f1d6c1e-0000-4000-8000-0000000000aa"


def _bind_platform_administrator(email: str = "platform@skillforge.test") -> None:
    """Point the seeded platform administrator (or another user made one) at the fake provider."""
    with get_migration_engine().begin() as connection:
        previous = connection.execute(text("SELECT id, display_name FROM users WHERE email = :email"), {"email": email}).mappings().one()
        replacement = connection.execute(text("SELECT gen_random_uuid()")).scalar_one()
        connection.execute(text("UPDATE users SET email = NULL WHERE id = :id"), {"id": previous["id"]})
        connection.execute(
            text("INSERT INTO users (id, issuer, subject, email, display_name) VALUES (:id, :issuer, :subject, :email, :name)"),
            {"id": replacement, "issuer": ISSUER, "subject": PLATFORM_SUBJECT, "email": email, "name": previous["display_name"]},
        )
        connection.execute(text("INSERT INTO platform_administrators (user_id) VALUES (:id)"), {"id": replacement})
        connection.execute(
            text("UPDATE organization_memberships SET user_id = :new WHERE user_id = :old"),
            {"new": replacement, "old": previous["id"]},
        )


def _platform_sign_in(client: TestClient, fake: FakeProvider, amr: list[str] | None):
    params = _start(client)
    claims = {} if amr is None else {"amr": amr}
    code = fake.authorize(subject=PLATFORM_SUBJECT, nonce=params["nonce"], challenge=params["code_challenge"], redirect_uri=params["redirect_uri"], **claims)
    return client.get("/api/v1/auth/callback", params={"code": code, "state": params["state"]}, follow_redirects=False)


@pytest.mark.parametrize("amr", [None, ["pwd"], "otp"])
def test_platform_administrator_without_a_second_factor_gets_no_session(client: TestClient, fake: FakeProvider, amr) -> None:
    _bind_platform_administrator()
    response = _platform_sign_in(client, fake, amr)
    assert _login_error(response) == "mfa_required"
    assert not any(c.startswith("sf_session=") for c in response.headers.get_list("set-cookie"))
    assert client.get("/api/v1/me").status_code == 401
    with get_migration_engine().connect() as connection:
        denied = connection.execute(text("SELECT count(*) FROM audit_events WHERE action = 'auth.mfa_required' AND organization_id IS NULL")).scalar_one()
    assert denied >= 1


def test_platform_administrator_with_otp_gets_platform_permissions(client: TestClient, fake: FakeProvider) -> None:
    _bind_platform_administrator()
    response = _platform_sign_in(client, fake, ["pwd", "otp"])
    assert _login_error(response) is None
    me = client.get("/api/v1/me").json()
    assert {"platform.organizations.manage", "platform.audit.read"} <= set(me["permissions"])


def test_platform_administrator_with_a_membership_and_no_mfa_keeps_only_staff_permissions(client: TestClient, fake: FakeProvider) -> None:
    _bind_platform_administrator("admin@acme.test")
    response = _platform_sign_in(client, fake, ["pwd"])
    assert _login_error(response) is None
    client.headers["x-csrf-token"] = client.cookies["sf_csrf"]
    me = client.get("/api/v1/me").json()
    assert not any(permission.startswith("platform.") for permission in me["permissions"])
    assert client.post("/api/v1/organizations", json={"slug": f"nomfa-{uuid4().hex[:6]}", "name": "No MFA"}).status_code == 403
    assert client.get("/api/v1/platform/audit-events").status_code == 403

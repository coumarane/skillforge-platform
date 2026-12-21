"""Platform administrator session limits, recent second factor and re-authentication (issue #246)."""

import time
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import login
from tests.integration.test_oidc import PLATFORM_SUBJECT, _bind_platform_administrator, _login_error, fake  # noqa: F401
from tests.oidc_fake import FakeProvider

from skillforge.config import Settings, get_settings
from skillforge.db import get_migration_engine


def _session_id(client: TestClient) -> str:
    from skillforge.ids import hash_secret

    with get_migration_engine().connect() as connection:
        return str(
            connection.execute(text("SELECT id FROM sessions WHERE token_hash = :hash"), {"hash": hash_secret(client.cookies["sf_session"])}).scalar_one()
        )


def _age_session(client: TestClient, **columns: timedelta) -> None:
    """Move session timestamps into the past, as if time had passed."""
    assignments = ", ".join(f"{column} = now() - make_interval(secs => :{column})" for column in columns)
    with get_migration_engine().begin() as connection:
        connection.execute(
            text(f"UPDATE sessions SET {assignments} WHERE id = :id"),
            {"id": _session_id(client), **{column: delta.total_seconds() for column, delta in columns.items()}},
        )


def _ended_reasons(user_email: str) -> list[str]:
    with get_migration_engine().connect() as connection:
        return list(
            connection.execute(
                text(
                    """
                    SELECT metadata ->> 'reason' FROM audit_events
                    WHERE action = 'auth.platform_access_ended' AND organization_id IS NULL
                      AND actor_user_id = (SELECT id FROM users WHERE email = :email)
                    ORDER BY occurred_at
                    """
                ),
                {"email": user_email},
            ).scalars()
        )


def _make_platform_administrator(email: str) -> None:
    with get_migration_engine().begin() as connection:
        connection.execute(
            text("INSERT INTO platform_administrators (user_id) SELECT id FROM users WHERE email = :email ON CONFLICT DO NOTHING"),
            {"email": email},
        )


def _new_slug() -> str:
    return f"lim-{uuid4().hex[:8]}"


# Defaults and settings


def test_defaults_match_the_approved_limits() -> None:
    settings = Settings()
    assert settings.platform_session_max_minutes == 60
    assert settings.platform_session_idle_minutes == 15
    assert settings.platform_recent_mfa_minutes == 5
    assert settings.break_glass_max_minutes == 30


# Maximum lifetime and idle timeout, enforced on every request


def test_platform_only_session_ends_at_its_maximum_age(client: TestClient) -> None:
    login(client, "platform@skillforge.test")
    assert client.get("/api/v1/organizations").status_code == 200
    _age_session(client, platform_expires_at=timedelta(seconds=1))
    assert client.get("/api/v1/organizations").status_code == 401
    # The session is revoked, not only stripped: the next request is refused too.
    assert client.get("/api/v1/me").status_code == 401
    assert _ended_reasons("platform@skillforge.test")[-1] == "max_age"


def test_platform_only_session_ends_after_the_idle_timeout(client: TestClient) -> None:
    login(client, "platform@skillforge.test")
    _age_session(client, last_seen_at=timedelta(minutes=15, seconds=1))
    assert client.get("/api/v1/platform/audit-events").status_code == 401
    assert client.get("/api/v1/me").status_code == 401
    assert _ended_reasons("platform@skillforge.test")[-1] == "idle"


def test_activity_inside_the_idle_window_keeps_the_session(client: TestClient) -> None:
    login(client, "platform@skillforge.test")
    _age_session(client, last_seen_at=timedelta(minutes=14))
    assert client.get("/api/v1/organizations").status_code == 200
    with get_migration_engine().connect() as connection:
        idle = connection.execute(text("SELECT now() - last_seen_at FROM sessions WHERE id = :id"), {"id": _session_id(client)}).scalar_one()
    assert idle < timedelta(minutes=1)


def test_activity_does_not_extend_the_maximum_age(client: TestClient) -> None:
    login(client, "platform@skillforge.test")
    with get_migration_engine().connect() as connection:
        before = connection.execute(text("SELECT platform_expires_at FROM sessions WHERE id = :id"), {"id": _session_id(client)}).scalar_one()
    for _ in range(3):
        assert client.get("/api/v1/organizations").status_code == 200
    with get_migration_engine().connect() as connection:
        after = connection.execute(text("SELECT platform_expires_at FROM sessions WHERE id = :id"), {"id": _session_id(client)}).scalar_one()
    assert after == before
    assert timedelta(minutes=59) < before - datetime.now(UTC) <= timedelta(minutes=60)


def test_member_who_is_a_platform_administrator_keeps_staff_access_when_platform_access_ends(client: TestClient) -> None:
    _make_platform_administrator("admin@acme.test")
    login(client, "admin@acme.test")
    assert "platform.organizations.manage" in client.get("/api/v1/me").json()["permissions"]
    _age_session(client, last_seen_at=timedelta(minutes=16))
    me = client.get("/api/v1/me")
    assert me.status_code == 200
    assert not any(permission.startswith("platform.") for permission in me.json()["permissions"])
    assert me.json()["platformAccess"] is None
    assert client.get("/api/v1/organizations").status_code == 403
    assert client.get("/api/v1/members").status_code == 200
    # Activity after the lapse does not bring platform access back.
    assert client.get("/api/v1/organizations").status_code == 403
    assert _ended_reasons("admin@acme.test") == ["idle"]


def test_staff_sessions_without_platform_access_have_no_idle_timeout(client: TestClient) -> None:
    login(client, "recruiter@acme.test")
    _age_session(client, last_seen_at=timedelta(hours=2))
    assert client.get("/api/v1/me").status_code == 200


def test_removing_the_platform_role_takes_effect_on_the_next_request(client: TestClient) -> None:
    login(client, "platform@skillforge.test")
    assert client.get("/api/v1/organizations").status_code == 200
    with get_migration_engine().begin() as connection:
        connection.execute(text("DELETE FROM platform_administrators WHERE user_id = (SELECT id FROM users WHERE email = 'platform@skillforge.test')"))
    assert client.get("/api/v1/organizations").status_code == 403
    assert client.get("/api/v1/platform/audit-events").status_code == 403


def test_me_reports_the_platform_deadlines(client: TestClient) -> None:
    login(client, "platform@skillforge.test")
    access = client.get("/api/v1/me").json()["platformAccess"]
    now = datetime.now(UTC)
    assert timedelta(minutes=59) < datetime.fromisoformat(access["expiresAt"]) - now <= timedelta(minutes=60)
    assert timedelta(minutes=4) < datetime.fromisoformat(access["recentAuthenticationUntil"]) - now <= timedelta(minutes=5)
    assert access["idleTimeoutMinutes"] == 15
    login(client, "recruiter@acme.test")
    assert client.get("/api/v1/me").json()["platformAccess"] is None


# Recent second factor for sensitive operations


def test_sensitive_operations_need_a_recent_second_factor(client: TestClient) -> None:
    login(client, "platform@skillforge.test")
    organization = client.post("/api/v1/organizations", json={"slug": _new_slug(), "name": "Fresh"})
    assert organization.status_code == 201, organization.text
    _age_session(client, auth_time=timedelta(minutes=5, seconds=1))
    refused = client.post("/api/v1/organizations", json={"slug": _new_slug(), "name": "Stale"})
    assert refused.status_code == 401
    assert refused.json()["type"] == "urn:skillforge:problem:reauthentication-required"
    break_glass = client.post(
        "/api/v1/break-glass",
        json={"organizationId": organization.json()["id"], "reason": "Incident review for support", "durationMinutes": 10},
    )
    assert break_glass.status_code == 401
    assert client.post(f"/api/v1/organizations/{organization.json()['id']}:suspend").status_code == 401
    # Reads and the session itself are unaffected: only the sensitive operations ask for a fresh sign-in.
    assert client.get("/api/v1/organizations").status_code == 200
    assert client.get("/api/v1/platform/audit-events").status_code == 200
    with get_migration_engine().connect() as connection:
        assert (
            connection.execute(text("SELECT count(*) FROM break_glass_grants WHERE organization_id = :id"), {"id": organization.json()["id"]}).scalar_one() == 0
        )
        status = connection.execute(text("SELECT status FROM organizations WHERE id = :id"), {"id": organization.json()["id"]}).scalar_one()
    assert status == "active"


def test_revoking_break_glass_does_not_need_a_fresh_sign_in(client: TestClient) -> None:
    login(client, "platform@skillforge.test")
    organization_id = client.post("/api/v1/organizations", json={"slug": _new_slug(), "name": "Revoke"}).json()["id"]
    grant = client.post("/api/v1/break-glass", json={"organizationId": organization_id, "reason": "Incident review for support"})
    assert grant.status_code == 201, grant.text
    _age_session(client, auth_time=timedelta(minutes=20))
    assert client.post(f"/api/v1/break-glass/{grant.json()['id']}:revoke").status_code == 200


# Emergency access grants


def test_break_glass_defaults_to_and_is_capped_at_thirty_minutes(client: TestClient) -> None:
    login(client, "platform@skillforge.test")
    organization_id = client.post("/api/v1/organizations", json={"slug": _new_slug(), "name": "Grant"}).json()["id"]
    reason = "Incident review for support"
    too_long = client.post("/api/v1/break-glass", json={"organizationId": organization_id, "reason": reason, "durationMinutes": 31})
    assert too_long.status_code == 422
    default = client.post("/api/v1/break-glass", json={"organizationId": organization_id, "reason": reason})
    assert default.status_code == 201, default.text
    with get_migration_engine().connect() as connection:
        lifetime = connection.execute(text("SELECT expires_at - created_at FROM break_glass_grants WHERE id = :id"), {"id": default.json()["id"]}).scalar_one()
    assert lifetime == timedelta(minutes=30)
    assert client.post("/api/v1/break-glass", json={"organizationId": organization_id, "reason": reason, "durationMinutes": 30}).status_code == 201


def test_break_glass_maximum_is_configurable(client: TestClient, monkeypatch) -> None:
    monkeypatch.setenv("BREAK_GLASS_MAX_MINUTES", "10")
    get_settings.cache_clear()
    try:
        login(client, "platform@skillforge.test")
        organization_id = client.post("/api/v1/organizations", json={"slug": _new_slug(), "name": "Short"}).json()["id"]
        reason = "Incident review for support"
        assert client.post("/api/v1/break-glass", json={"organizationId": organization_id, "reason": reason, "durationMinutes": 11}).status_code == 422
        assert client.post("/api/v1/break-glass", json={"organizationId": organization_id, "reason": reason, "durationMinutes": 10}).status_code == 201
    finally:
        monkeypatch.delenv("BREAK_GLASS_MAX_MINUTES")
        get_settings.cache_clear()


def test_platform_access_ending_does_not_keep_a_break_glass_read_open(client: TestClient) -> None:
    from tests.integration.test_platform import _publish_and_submit

    attempt_id = _publish_and_submit(client)
    login(client, "platform@skillforge.test")
    with get_migration_engine().connect() as connection:
        organization_id = connection.execute(text("SELECT organization_id FROM attempts WHERE id = :id"), {"id": attempt_id}).scalar_one()
    assert client.post("/api/v1/break-glass", json={"organizationId": str(organization_id), "reason": "Incident review for support"}).status_code == 201
    assert client.get(f"/api/v1/attempts/{attempt_id}/submissions").status_code == 200
    _age_session(client, last_seen_at=timedelta(minutes=16))
    assert client.get(f"/api/v1/attempts/{attempt_id}/submissions").status_code == 401


# Sign-in through the identity provider: auth_time, re-authentication and session replacement


def _start(client: TestClient, **params: str) -> dict[str, str]:
    response = client.get("/api/v1/auth/login", params={"returnTo": "/", **params}, follow_redirects=False)
    assert response.status_code == 302, response.text
    return {key: values[0] for key, values in parse_qs(urlsplit(response.headers["location"]).query).items()}


def _callback(client: TestClient, fake: FakeProvider, params: dict[str, str], *, auth_time: int | None, amr: list[str] | None = None):
    code = fake.authorize(
        subject=PLATFORM_SUBJECT,
        nonce=params["nonce"],
        challenge=params["code_challenge"],
        redirect_uri=params["redirect_uri"],
        amr=amr or ["pwd", "otp"],
        auth_time=auth_time,
    )
    return client.get("/api/v1/auth/callback", params={"code": code, "state": params["state"]}, follow_redirects=False)


def test_ordinary_sign_in_does_not_force_the_provider_to_authenticate_again(client: TestClient, fake: FakeProvider) -> None:
    params = _start(client)
    assert "prompt" not in params and "max_age" not in params


def test_reauthentication_asks_the_provider_for_a_fresh_sign_in(client: TestClient, fake: FakeProvider) -> None:
    params = _start(client, reauthenticate="true")
    assert params["prompt"] == "login"
    assert params["max_age"] == "0"


def test_old_provider_sign_in_sends_a_platform_administrator_to_reauthenticate(client: TestClient, fake: FakeProvider) -> None:
    _bind_platform_administrator()
    response = _callback(client, fake, _start(client), auth_time=int(time.time()) - 61 * 60)
    assert response.status_code == 302
    location = urlsplit(response.headers["location"])
    assert location.path == "/api/v1/auth/login"
    assert parse_qs(location.query) == {"reauthenticate": ["true"]}
    assert not any(c.startswith("sf_session=") for c in response.headers.get_list("set-cookie"))


def test_sign_in_without_auth_time_carries_no_platform_access(client: TestClient, fake: FakeProvider) -> None:
    _bind_platform_administrator()
    response = _callback(client, fake, _start(client), auth_time=None)
    assert urlsplit(response.headers["location"]).path == "/api/v1/auth/login"


def test_reauthentication_refuses_a_reused_provider_sign_in(client: TestClient, fake: FakeProvider) -> None:
    _bind_platform_administrator()
    params = _start(client, reauthenticate="true")
    response = _callback(client, fake, params, auth_time=int(time.time()) - 10 * 60)
    assert _login_error(response) == "reauthentication_failed"
    assert client.get("/api/v1/me").status_code == 401


def test_reauthentication_without_a_second_factor_grants_nothing(client: TestClient, fake: FakeProvider) -> None:
    _bind_platform_administrator()
    response = _callback(client, fake, _start(client, reauthenticate="true"), auth_time=int(time.time()), amr=["pwd"])
    assert _login_error(response) == "mfa_required"


def test_sign_in_ten_minutes_old_allows_reads_but_not_sensitive_operations(client: TestClient, fake: FakeProvider) -> None:
    _bind_platform_administrator()
    response = _callback(client, fake, _start(client), auth_time=int(time.time()) - 10 * 60)
    assert _login_error(response) is None
    client.headers["x-csrf-token"] = client.cookies["sf_csrf"]
    assert client.get("/api/v1/organizations").status_code == 200
    refused = client.post("/api/v1/organizations", json={"slug": _new_slug(), "name": "Needs fresh"})
    assert refused.status_code == 401
    assert refused.json()["type"] == "urn:skillforge:problem:reauthentication-required"
    # The platform deadline runs from the provider sign-in, not from this callback.
    expires = datetime.fromisoformat(client.get("/api/v1/me").json()["platformAccess"]["expiresAt"])
    assert timedelta(minutes=49) < expires - datetime.now(UTC) <= timedelta(minutes=50, seconds=5)


def test_reauthentication_restores_sensitive_operations_and_replaces_the_old_session(client: TestClient, fake: FakeProvider) -> None:
    _bind_platform_administrator()
    _callback(client, fake, _start(client), auth_time=int(time.time()) - 10 * 60)
    client.headers["x-csrf-token"] = client.cookies["sf_csrf"]
    old_session = client.cookies["sf_session"]
    assert client.post("/api/v1/organizations", json={"slug": _new_slug(), "name": "Before"}).status_code == 401
    response = _callback(client, fake, _start(client, reauthenticate="true"), auth_time=int(time.time()))
    assert _login_error(response) is None
    client.headers["x-csrf-token"] = client.cookies["sf_csrf"]
    assert client.post("/api/v1/organizations", json={"slug": _new_slug(), "name": "After"}).status_code == 201
    client.cookies.set("sf_session", old_session)
    assert client.get("/api/v1/me").status_code == 401


def test_member_with_an_old_provider_sign_in_gets_staff_access_only(client: TestClient, fake: FakeProvider) -> None:
    _bind_platform_administrator("admin@acme.test")
    response = _callback(client, fake, _start(client), auth_time=int(time.time()) - 61 * 60)
    assert _login_error(response) is None
    me = client.get("/api/v1/me").json()
    assert me["platformAccess"] is None
    assert not any(permission.startswith("platform.") for permission in me["permissions"])
    assert "members.read" in me["permissions"] or me["activeOrganization"] is not None


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        ("PLATFORM_SESSION_MAX_MINUTES", "0"),
        ("PLATFORM_SESSION_MAX_MINUTES", "721"),
        ("PLATFORM_SESSION_IDLE_MINUTES", "61"),
        ("PLATFORM_RECENT_MFA_MINUTES", "61"),
        ("BREAK_GLASS_MAX_MINUTES", "61"),
        ("BREAK_GLASS_MAX_MINUTES", "0"),
    ],
)
def test_out_of_range_limits_are_refused(monkeypatch, variable: str, value: str) -> None:
    monkeypatch.setenv(variable, value)
    with pytest.raises(RuntimeError):
        Settings()

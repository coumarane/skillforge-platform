"""Staff invitations, membership changes, and session revocation."""

from urllib.parse import parse_qs, urlsplit

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import join_organization, login
from tests.oidc_fake import CLIENT_ID, CLIENT_SECRET, ISSUER, FakeProvider

from skillforge import identity
from skillforge.config import get_settings
from skillforge.db import get_migration_engine

REDIRECT_URI = "http://testserver/api/v1/auth/callback"
INVITEE_SUBJECT = "4f1d6c1e-0000-4000-8000-000000000099"


def _membership_id(email: str) -> str:
    with get_migration_engine().begin() as connection:
        return str(
            connection.execute(
                text(
                    """
                    SELECT m.id FROM organization_memberships m
                    JOIN users u ON u.id = m.user_id
                    JOIN organizations o ON o.id = m.organization_id
                    WHERE u.email = :email AND o.slug = 'acme'
                    """
                ),
                {"email": email},
            ).scalar_one()
        )


def _token_from_accept_url(url: str) -> str:
    return parse_qs(urlsplit(url).query)["token"][0]


def test_admin_invites_a_colleague_and_the_token_is_stored_hashed(client: TestClient) -> None:
    login(client, "admin@acme.test")
    created = client.post(
        "/api/v1/member-invitations",
        json={"email": "New.Staff@Example.Test", "displayName": "New Staff", "roles": ["recruiter"]},
    )
    assert created.status_code == 201, created.text
    body = created.json()
    token = _token_from_accept_url(body["acceptUrl"])
    assert body["email"] == "new.staff@example.test"
    with get_migration_engine().begin() as connection:
        stored = connection.execute(text("SELECT token_hash, email FROM member_invitations WHERE id = :id"), {"id": body["id"]}).mappings().one()
    assert stored["token_hash"] != token
    assert token not in stored["token_hash"]
    listed = client.get("/api/v1/member-invitations")
    assert listed.status_code == 200
    assert token not in listed.text


def test_recruiter_cannot_invite_staff_or_read_member_emails(client: TestClient) -> None:
    login(client, "recruiter@acme.test")
    denied = client.post("/api/v1/member-invitations", json={"email": "x@example.test", "roles": ["recruiter"]})
    assert denied.status_code == 403
    listed = client.get("/api/v1/members")
    assert listed.status_code == 200, listed.text
    assert listed.json()["data"]
    assert all("email" not in row for row in listed.json()["data"])
    admin_list = None
    login(client, "admin@acme.test")
    admin_list = client.get("/api/v1/members")
    assert any(row.get("email") == "recruiter@acme.test" for row in admin_list.json()["data"])


def test_candidate_and_platform_roles_are_rejected(client: TestClient) -> None:
    login(client, "admin@acme.test")
    for roles in (["candidate"], ["platform_administrator"], ["recruiter", "challenges.solutions.read"]):
        response = client.post("/api/v1/member-invitations", json={"email": "role@example.test", "roles": roles})
        assert response.status_code == 422, roles


def test_suspend_revokes_sessions_and_the_next_request_is_unauthorized(client: TestClient) -> None:
    login(client, "recruiter@acme.test")
    recruiter = TestClient(client.app)
    recruiter.cookies.update(client.cookies)
    recruiter.headers["x-csrf-token"] = client.headers["x-csrf-token"]
    login(client, "admin@acme.test")
    suspended = client.post(f"/api/v1/members/{_membership_id('recruiter@acme.test')}:suspend", json={"reason": "left"})
    assert suspended.status_code == 200, suspended.text
    blocked = recruiter.get("/api/v1/me")
    assert blocked.status_code == 401
    login_again = recruiter.post("/api/v1/auth/dev-login", json={"email": "recruiter@acme.test"})
    assert login_again.status_code in {401, 403}


def test_last_administrator_cannot_drop_the_role(client: TestClient) -> None:
    login(client, "admin@acme.test")
    response = client.put(
        f"/api/v1/members/{_membership_id('admin@acme.test')}/roles",
        json={"roles": ["recruiter"]},
    )
    assert response.status_code == 409
    assert response.json()["type"] == "urn:skillforge:problem:last-administrator"


def test_cross_tenant_member_ids_are_404(client: TestClient) -> None:
    foreign_org = join_organization("author@acme.test", "globex", "organization_administrator")
    with get_migration_engine().begin() as connection:
        foreign_member = str(
            connection.execute(
                text("SELECT id FROM organization_memberships WHERE organization_id = :organization_id"),
                {"organization_id": foreign_org},
            ).scalar_one()
        )
    login(client, "admin@acme.test")
    assert client.get(f"/api/v1/members/{foreign_member}").status_code == 404
    assert client.post(f"/api/v1/members/{foreign_member}:suspend", json={}).status_code == 404


def test_users_issuer_and_subject_cannot_be_updated() -> None:
    with get_migration_engine().begin() as connection:
        try:
            connection.execute(text("UPDATE users SET subject = 'changed' WHERE email = 'admin@acme.test'"))
            raise AssertionError("identity update should fail")
        except Exception as exc:
            assert "immutable" in str(exc).lower()


def _oidc_client(monkeypatch) -> tuple[TestClient, FakeProvider]:
    provider = FakeProvider()
    monkeypatch.setattr(identity, "http_client", provider.client_factory())
    monkeypatch.setenv("OIDC_ISSUER_URL", ISSUER)
    monkeypatch.setenv("OIDC_CLIENT_ID", CLIENT_ID)
    monkeypatch.setenv("OIDC_CLIENT_SECRET", CLIENT_SECRET)
    monkeypatch.setenv("OIDC_REDIRECT_URI", REDIRECT_URI)
    get_settings.cache_clear()
    identity.reset_provider()
    from skillforge.main import app

    return TestClient(app), provider


def _accept(client: TestClient, fake: FakeProvider, token: str, *, email: str, verified: bool = True, subject: str = INVITEE_SUBJECT):
    started = client.post("/api/v1/auth/login:invitation", json={"token": token})
    assert started.status_code == 200, started.text
    location = urlsplit(started.json()["authorizationUrl"])
    params = {key: values[0] for key, values in parse_qs(location.query).items()}
    code = fake.authorize(
        subject=subject,
        nonce=params["nonce"],
        challenge=params["code_challenge"],
        redirect_uri=params["redirect_uri"],
        email=email,
        email_verified=verified,
        name="New Staff",
    )
    return client.get("/api/v1/auth/callback", params={"code": code, "state": params["state"]}, follow_redirects=False)


def test_invitation_acceptance_binds_issuer_and_subject(client: TestClient, monkeypatch) -> None:
    login(client, "admin@acme.test")
    created = client.post("/api/v1/member-invitations", json={"email": "join@example.test", "roles": ["interviewer"]})
    token = _token_from_accept_url(created.json()["acceptUrl"])
    oidc, fake = _oidc_client(monkeypatch)
    try:
        accepted = _accept(oidc, fake, token, email="join@example.test")
        assert accepted.status_code == 302, accepted.text
        assert "login_error" not in accepted.headers.get("location", "")
        oidc.headers["x-csrf-token"] = accepted.cookies["sf_csrf"]
        me = oidc.get("/api/v1/me")
        assert me.status_code == 200, me.text
        assert "assessments.score" in me.json()["permissions"]
        reused = oidc.post("/api/v1/auth/login:invitation", json={"token": token})
        assert reused.status_code == 404
        with get_migration_engine().begin() as connection:
            row = connection.execute(text("SELECT issuer, subject FROM users WHERE email = 'join@example.test'")).mappings().one()
        assert row["issuer"] == ISSUER
        assert row["subject"] == INVITEE_SUBJECT
    finally:
        get_settings.cache_clear()
        identity.reset_provider()


def test_invitation_acceptance_requires_a_matching_verified_email(client: TestClient, monkeypatch) -> None:
    login(client, "admin@acme.test")
    created = client.post("/api/v1/member-invitations", json={"email": "match@example.test", "roles": ["auditor"]})
    token = _token_from_accept_url(created.json()["acceptUrl"])
    oidc, fake = _oidc_client(monkeypatch)
    try:
        mismatched = _accept(oidc, fake, token, email="other@example.test")
        assert "login_error=invitation_email_mismatch" in mismatched.headers["location"]
        unverified = _accept(oidc, fake, token, email="match@example.test", verified=False)
        assert "login_error=invitation_email_mismatch" in unverified.headers["location"]
        unknown = client.post("/api/v1/auth/login:invitation", json={"token": "not-a-real-token"})
        assert unknown.status_code == 404
        with get_migration_engine().begin() as connection:
            used = connection.execute(text("SELECT used_at FROM member_invitations WHERE email = 'match@example.test'")).scalar_one()
        assert used is None
    finally:
        get_settings.cache_clear()
        identity.reset_provider()


def test_unknown_identity_without_invitation_still_has_no_account(client: TestClient, monkeypatch) -> None:
    oidc, fake = _oidc_client(monkeypatch)
    try:
        started = oidc.get("/api/v1/auth/login", follow_redirects=False)
        params = {key: values[0] for key, values in parse_qs(urlsplit(started.headers["location"]).query).items()}
        code = fake.authorize(
            subject="no-such-user",
            nonce=params["nonce"],
            challenge=params["code_challenge"],
            redirect_uri=params["redirect_uri"],
        )
        response = oidc.get("/api/v1/auth/callback", params={"code": code, "state": params["state"]}, follow_redirects=False)
        assert "login_error=no_account" in response.headers["location"]
    finally:
        get_settings.cache_clear()
        identity.reset_provider()

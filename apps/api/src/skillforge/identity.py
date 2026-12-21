"""OIDC authorization code flow with PKCE, and staff session issuance.

Tokens from the provider never leave this module: the browser receives only the
opaque SkillForge session cookie. Pending logins are single use and stored with
the state value hashed.
"""

import base64
import hashlib
import secrets
import time
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import urlencode
from uuid import UUID

import httpx
import jwt
from sqlalchemy import text
from sqlalchemy.orm import Session

from skillforge.config import get_settings
from skillforge.db import apply_context
from skillforge.errors import NotFound, PermissionDenied, SkillForgeError
from skillforge.ids import hash_secret, uuid7

LOGIN_REQUEST_TTL = timedelta(minutes=10)
HTTP_TIMEOUT = 5.0
ALLOWED_ALGORITHMS = ["RS256", "RS384", "RS512", "PS256", "ES256"]
DISCOVERY_TTL_SECONDS = 300
# Clock skew allowed between SkillForge and the identity provider when checking auth_time.
AUTH_TIME_LEEWAY = timedelta(seconds=30)


class LoginFailed(SkillForgeError):
    """Any callback failure. The detail is a stable code safe to show users."""

    status = 400
    type = "urn:skillforge:problem:login-failed"
    title = "Sign-in failed"


class ReauthenticationNeeded(LoginFailed):
    """The provider returned an old sign-in for a platform-only administrator: the callback asks for a fresh one."""


def safe_return_path(value: str | None) -> str:
    """Only same-origin absolute paths; anything else falls back to '/'."""
    if not value or not value.startswith("/") or value.startswith("//") or "\\" in value:
        return "/"
    if any(ord(ch) < 0x20 for ch in value):
        return "/"
    return value


def pkce_challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


# Tests replace this factory with one that uses httpx.MockTransport.
def http_client() -> httpx.Client:
    return httpx.Client(timeout=HTTP_TIMEOUT, follow_redirects=False)


class OidcProvider:
    def __init__(self, issuer: str, client_id: str, client_secret: str) -> None:
        self.issuer = issuer.rstrip("/")
        self.client_id = client_id
        self.client_secret = client_secret
        self._metadata: dict[str, Any] | None = None
        self._metadata_at = 0.0
        self._jwks: jwt.PyJWKSet | None = None

    def metadata(self) -> dict[str, Any]:
        if self._metadata is None or time.monotonic() - self._metadata_at > DISCOVERY_TTL_SECONDS:
            with http_client() as client:
                response = client.get(self.issuer + "/.well-known/openid-configuration")
            response.raise_for_status()
            document = response.json()
            if document.get("issuer", "").rstrip("/") != self.issuer:
                raise LoginFailed("provider_misconfigured")
            self._metadata = document
            self._metadata_at = time.monotonic()
            self._jwks = None
        return self._metadata

    def _signing_key(self, token: str, refresh: bool = False) -> Any:
        if self._jwks is None or refresh:
            with http_client() as client:
                response = client.get(self.metadata()["jwks_uri"])
            response.raise_for_status()
            self._jwks = jwt.PyJWKSet.from_dict(response.json())
        kid = jwt.get_unverified_header(token).get("kid")
        for key in self._jwks.keys:
            if key.key_id == kid:
                return key.key
        if not refresh:
            return self._signing_key(token, refresh=True)
        raise LoginFailed("invalid_token")

    def authorization_url(self, *, redirect_uri: str, state: str, nonce: str, challenge: str, reauthenticate: bool = False) -> str:
        params = {
            "response_type": "code",
            "client_id": self.client_id,
            "redirect_uri": redirect_uri,
            "scope": "openid email profile",
            "state": state,
            "nonce": nonce,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
        if reauthenticate:
            # OIDC Core 3.1.2.1: the provider must authenticate the user again, even with a live provider session,
            # and must return auth_time.
            params.update(prompt="login", max_age="0")
        return self.metadata()["authorization_endpoint"] + "?" + urlencode(params)

    def exchange(self, *, code: str, verifier: str, redirect_uri: str) -> str:
        with http_client() as client:
            response = client.post(
                self.metadata()["token_endpoint"],
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": redirect_uri,
                    "code_verifier": verifier,
                },
                auth=(self.client_id, self.client_secret),
            )
        if response.status_code != 200:
            raise LoginFailed("token_exchange_failed")
        id_token = response.json().get("id_token")
        if not isinstance(id_token, str):
            raise LoginFailed("token_exchange_failed")
        return id_token

    def validate_id_token(self, id_token: str, *, nonce: str) -> dict[str, Any]:
        try:
            claims = jwt.decode(
                id_token,
                key=self._signing_key(id_token),
                algorithms=ALLOWED_ALGORITHMS,
                audience=self.client_id,
                issuer=self.metadata()["issuer"],
                leeway=30,
                options={"require": ["exp", "iat", "iss", "aud", "sub", "nonce"]},
            )
        except jwt.PyJWTError as exc:
            raise LoginFailed("invalid_token") from exc
        if not secrets.compare_digest(str(claims["nonce"]), nonce):
            raise LoginFailed("invalid_token")
        audience = claims["aud"]
        if isinstance(audience, list) and len(audience) > 1 and claims.get("azp") != self.client_id:
            raise LoginFailed("invalid_token")
        return claims

    def logout_url(self, post_logout_redirect_uri: str) -> str | None:
        endpoint = self.metadata().get("end_session_endpoint")
        if not endpoint:
            return None
        return endpoint + "?" + urlencode({"client_id": self.client_id, "post_logout_redirect_uri": post_logout_redirect_uri})


_provider: OidcProvider | None = None


def provider() -> OidcProvider:
    global _provider
    settings = get_settings()
    if not settings.oidc_issuer_url or not settings.oidc_client_id or not settings.oidc_client_secret:
        raise NotFound("sign-in is not configured")
    if _provider is None or _provider.issuer != settings.oidc_issuer_url.rstrip("/") or _provider.client_id != settings.oidc_client_id:
        _provider = OidcProvider(settings.oidc_issuer_url, settings.oidc_client_id, settings.oidc_client_secret)
    return _provider


def reset_provider() -> None:
    global _provider
    _provider = None


def begin_login(session: Session, return_to: str | None, member_invitation_id: UUID | None = None, *, reauthenticate: bool = False) -> str:
    oidc = provider()
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(64)
    url = oidc.authorization_url(
        redirect_uri=get_settings().oidc_redirect_uri,
        state=state,
        nonce=nonce,
        challenge=pkce_challenge(verifier),
        reauthenticate=reauthenticate,
    )
    session.execute(
        text(
            """
            INSERT INTO oidc_login_requests (
              id, state_hash, nonce, code_verifier, return_to, expires_at, member_invitation_id, reauthenticate
            ) VALUES (
              :id, :state_hash, :nonce, :code_verifier, :return_to, :expires_at, :member_invitation_id, :reauthenticate
            )
            """
        ),
        {
            "id": uuid7(),
            "state_hash": hash_secret(state),
            "nonce": nonce,
            "code_verifier": verifier,
            "return_to": safe_return_path(return_to),
            "expires_at": datetime.now().astimezone() + LOGIN_REQUEST_TTL,
            "member_invitation_id": member_invitation_id,
            "reauthenticate": reauthenticate,
        },
    )
    session.execute(text("DELETE FROM oidc_login_requests WHERE expires_at < now()"))
    return url


def begin_invitation_login(session: Session, token: str) -> str:
    from skillforge.errors import InvitationInvalid
    from skillforge.organizations.members import invitation_is_open, lookup_invitation

    invitation = lookup_invitation(session, token)
    if not invitation_is_open(invitation):
        raise InvitationInvalid("invitation is invalid")
    assert invitation is not None
    return begin_login(session, "/", member_invitation_id=invitation["id"])


def complete_login(session: Session, *, state: str, code: str, correlation_id: str) -> tuple[dict[str, str], str]:
    """Return the issued session and the path to send the browser to."""
    # Single use: the row is consumed whether or not the rest succeeds.
    pending = (
        session.execute(
            text(
                """
            DELETE FROM oidc_login_requests
            WHERE state_hash = :state_hash
            RETURNING nonce, code_verifier, return_to, member_invitation_id, reauthenticate, created_at,
                      expires_at > now() AS fresh
            """
            ),
            {"state_hash": hash_secret(state)},
        )
        .mappings()
        .first()
    )
    session.commit()
    if pending is None or not pending["fresh"]:
        raise LoginFailed("expired")
    oidc = provider()
    id_token = oidc.exchange(code=code, verifier=pending["code_verifier"], redirect_uri=get_settings().oidc_redirect_uri)
    claims = oidc.validate_id_token(id_token, nonce=pending["nonce"])
    auth_time = authentication_time(claims)
    if pending["reauthenticate"] and (auth_time is None or auth_time < pending["created_at"] - AUTH_TIME_LEEWAY):
        # The provider reused an earlier sign-in instead of authenticating again.
        raise LoginFailed("reauthentication_failed")
    user = (
        session.execute(
            text("SELECT id FROM users WHERE issuer = :issuer AND subject = :subject"),
            {"issuer": claims["iss"], "subject": claims["sub"]},
        )
        .mappings()
        .first()
    )
    if pending["member_invitation_id"] is not None:
        user_id = accept_member_invitation(session, pending["member_invitation_id"], claims, correlation_id)
        try:
            issued = start_staff_session(session, user_id, method="invitation", correlation_id=correlation_id, mfa=mfa_satisfied(claims), auth_time=auth_time)
        except PermissionDenied as exc:
            raise LoginFailed("no_membership") from exc
        return issued, pending["return_to"]
    if user is None:
        # Accounts are provisioned by an administrator; sign-in never creates one.
        raise LoginFailed("no_account")
    name = claims.get("name") or claims.get("preferred_username")
    if isinstance(name, str) and name.strip():
        session.execute(
            text("UPDATE users SET display_name = :name, updated_at = now() WHERE id = :id"),
            {"name": name.strip()[:200], "id": user["id"]},
        )
    try:
        issued = start_staff_session(session, user["id"], method="oidc", correlation_id=correlation_id, mfa=mfa_satisfied(claims), auth_time=auth_time)
    except PermissionDenied as exc:
        raise LoginFailed("no_membership") from exc
    return issued, pending["return_to"]


def accept_member_invitation(session: Session, invitation_id: UUID, claims: dict[str, Any], correlation_id: str) -> UUID:
    """Bind a verified OIDC identity to a staff invitation. Failures leave the invitation unused."""
    from skillforge.organizations.members import normalize_email
    from skillforge.services import audit

    invitation = (
        session.execute(
            text(
                """
                SELECT id, organization_id, email, display_name, roles, expires_at, used_at, revoked_at
                FROM skillforge_lookup_member_invitation_id(:id)
                """
            ),
            {"id": invitation_id},
        )
        .mappings()
        .first()
    )
    if (
        invitation is None
        or invitation["used_at"] is not None
        or invitation["revoked_at"] is not None
        or invitation["expires_at"] <= datetime.now().astimezone()
    ):
        raise LoginFailed("invitation_invalid")
    verified = claims.get("email_verified") is True
    email = claims.get("email")
    if not verified or not isinstance(email, str) or normalize_email(email) != invitation["email"]:
        raise LoginFailed("invitation_email_mismatch")

    apply_context(
        session,
        organization_id=str(invitation["organization_id"]),
        user_id=None,
        candidate_id=None,
        platform_admin=False,
    )
    user = (
        session.execute(
            text("SELECT id FROM users WHERE issuer = :issuer AND subject = :subject"),
            {"issuer": claims["iss"], "subject": claims["sub"]},
        )
        .mappings()
        .first()
    )
    display_name = invitation["display_name"] or (claims.get("name") if isinstance(claims.get("name"), str) else None) or invitation["email"]
    if user is None:
        user_id = uuid7()
        session.execute(
            text(
                """
                INSERT INTO users (id, issuer, subject, email, display_name)
                VALUES (:id, :issuer, :subject, :email, :display_name)
                """
            ),
            {
                "id": user_id,
                "issuer": claims["iss"],
                "subject": claims["sub"],
                "email": invitation["email"],
                "display_name": str(display_name)[:200],
            },
        )
    else:
        user_id = user["id"]

    membership = (
        session.execute(
            text(
                """
                SELECT id, status FROM organization_memberships
                WHERE organization_id = :organization_id AND user_id = :user_id
                """
            ),
            {"organization_id": invitation["organization_id"], "user_id": user_id},
        )
        .mappings()
        .first()
    )
    if membership is None:
        membership_id = uuid7()
        session.execute(
            text(
                """
                INSERT INTO organization_memberships (id, organization_id, user_id, status)
                VALUES (:id, :organization_id, :user_id, 'active')
                """
            ),
            {"id": membership_id, "organization_id": invitation["organization_id"], "user_id": user_id},
        )
    else:
        membership_id = membership["id"]
        session.execute(
            text("UPDATE organization_memberships SET status = 'active', updated_at = now() WHERE id = :id"),
            {"id": membership_id},
        )
        session.execute(text("DELETE FROM membership_roles WHERE membership_id = :id"), {"id": membership_id})
    for role in invitation["roles"]:
        session.execute(
            text(
                """
                INSERT INTO membership_roles (membership_id, role_id, organization_id)
                SELECT :membership_id, id, :organization_id FROM roles WHERE key = :role
                """
            ),
            {"membership_id": membership_id, "organization_id": invitation["organization_id"], "role": role},
        )
    consumed = session.execute(
        text(
            """
            UPDATE member_invitations
            SET used_at = now(), accepted_user_id = :user_id
            WHERE id = :id AND used_at IS NULL AND revoked_at IS NULL AND expires_at > now()
            RETURNING id
            """
        ),
        {"id": invitation_id, "user_id": user_id},
    ).first()
    if consumed is None:
        raise LoginFailed("invitation_invalid")
    audit(
        session,
        organization_id=invitation["organization_id"],
        actor_user_id=user_id,
        action="member.joined",
        resource_type="membership",
        resource_id=str(membership_id),
        correlation_id=correlation_id,
        metadata={},
    )
    return user_id


def revoke_sessions(
    session: Session,
    *,
    user_id: UUID | None,
    organization_id: UUID,
    reason: str,
    actor_user_id: UUID | None,
    correlation_id: str,
) -> int:
    from skillforge.services import audit

    revoked = session.execute(
        text(
            """
            UPDATE sessions
            SET revoked_at = now()
            WHERE organization_id = :organization_id
              AND revoked_at IS NULL
              AND (CAST(:user_id AS uuid) IS NULL OR user_id = CAST(:user_id AS uuid))
            RETURNING id
            """
        ),
        {"organization_id": organization_id, "user_id": user_id},
    ).all()
    count = len(revoked)
    audit(
        session,
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        action="auth.sessions_revoked",
        resource_type="organization",
        resource_id=str(organization_id),
        correlation_id=correlation_id,
        metadata={"count": count, "reason": reason},
    )
    return count


def mfa_satisfied(claims: dict[str, Any]) -> bool:
    """True when the ID token's amr claim names a second factor accepted for platform administrators (S3)."""
    methods = claims.get("amr")
    if not isinstance(methods, list):
        return False
    accepted = {value.strip() for value in get_settings().platform_admin_mfa_amr.split(",") if value.strip()}
    return any(isinstance(method, str) and method in accepted for method in methods)


def authentication_time(claims: dict[str, Any]) -> datetime | None:
    """The ID token's auth_time claim: when the user last authenticated interactively at the provider."""
    value = claims.get("auth_time")
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return datetime.fromtimestamp(value, UTC)


def platform_deadline(auth_time: datetime | None) -> datetime | None:
    """When platform permissions end for a session whose second-factor sign-in happened at auth_time (issue #246).

    None when there is no usable sign-in time or the deadline has already passed.
    """
    if auth_time is None:
        return None
    deadline = auth_time + timedelta(minutes=get_settings().platform_session_max_minutes)
    return deadline if deadline > datetime.now(UTC) else None


def start_staff_session(
    session: Session,
    user_id: UUID,
    *,
    method: str,
    correlation_id: str,
    mfa: bool = False,
    auth_time: datetime | None = None,
) -> dict[str, str]:
    """Issue a staff session. One staff membership makes it active; with several, the user chooses (US-002).

    A platform administrator without a membership signs in only with MFA. With a membership and no MFA they get an
    ordinary staff session: load_principal withholds platform permissions from a session without MFA.

    Platform permissions last PLATFORM_SESSION_MAX_MINUTES from the provider's auth_time, not from this callback, so
    a provider session reused without a fresh sign-in does not restart the clock. A platform-only administrator whose
    sign-in is already too old is sent to sign in again (ReauthenticationNeeded).
    """
    from skillforge.organizations import staff_memberships
    from skillforge.services import audit, issue_session

    memberships = staff_memberships(session, user_id)
    platform = session.execute(
        text("SELECT 1 FROM platform_administrators WHERE user_id = :user_id"),
        {"user_id": user_id},
    ).first()
    if not memberships:
        if platform is None:
            raise PermissionDenied("user has no active organization")
        if not mfa:
            audit(
                session,
                organization_id=None,
                actor_user_id=user_id,
                action="auth.mfa_required",
                resource_type="session",
                resource_id=str(user_id),
                correlation_id=correlation_id,
                metadata={"method": method},
            )
            session.commit()
            raise LoginFailed("mfa_required")
        deadline = platform_deadline(auth_time)
        if deadline is None:
            raise ReauthenticationNeeded("reauthentication_required")
        apply_context(session, organization_id=None, user_id=str(user_id), candidate_id=None, platform_admin=True)
        issued = issue_session(session, user_id=user_id, organization_id=None, candidate_id=None, mfa=True, auth_time=auth_time, platform_expires_at=deadline)
        audit(
            session,
            organization_id=None,
            actor_user_id=user_id,
            action="auth.login",
            resource_type="session",
            resource_id=str(user_id),
            correlation_id=correlation_id,
            metadata={"method": method},
        )
        return issued
    deadline = platform_deadline(auth_time) if platform is not None and mfa else None
    if len(memberships) > 1:
        # No tenant yet, so nothing to audit in a tenant trail: the choice is audited as the login (organizations.py).
        return issue_session(session, user_id=user_id, organization_id=None, candidate_id=None, mfa=mfa, auth_time=auth_time, platform_expires_at=deadline)
    organization_id = memberships[0]["organization_id"]
    apply_context(session, organization_id=str(organization_id), user_id=str(user_id), candidate_id=None, platform_admin=False)
    issued = issue_session(
        session, user_id=user_id, organization_id=organization_id, candidate_id=None, mfa=mfa, auth_time=auth_time, platform_expires_at=deadline
    )
    audit(
        session,
        organization_id=organization_id,
        actor_user_id=user_id,
        action="auth.login",
        resource_type="session",
        resource_id=str(user_id),
        correlation_id=correlation_id,
        metadata={"method": method},
    )
    return issued


def logout_url() -> str | None:
    settings = get_settings()
    if not settings.oidc_issuer_url:
        return None
    try:
        return provider().logout_url(settings.public_app_url.rstrip("/") + "/")
    except (httpx.HTTPError, SkillForgeError):
        return None


def describe_user(session: Session, user_id: UUID) -> dict[str, Any]:
    row = session.execute(text("SELECT email, display_name FROM users WHERE id = :id"), {"id": user_id}).mappings().first()
    if row is None:
        raise NotFound("not found")
    return dict(row)

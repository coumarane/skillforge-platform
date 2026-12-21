"""In-process OpenID provider for tests: real RS256 signatures and PKCE checks."""

import base64
import hashlib
import json
import secrets
import time
from typing import Any
from urllib.parse import parse_qs

import httpx
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa

ISSUER = "https://idp.test/realms/skillforge"
CLIENT_ID = "skillforge-web"
CLIENT_SECRET = "test-client-secret"


def new_key() -> rsa.RSAPrivateKey:
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeProvider:
    def __init__(self) -> None:
        self.key = new_key()
        self.kid = "test-key"
        self.codes: dict[str, dict[str, Any]] = {}
        self.overrides: dict[str, Any] = {}
        self.signing_key: rsa.RSAPrivateKey | None = None

    def jwks(self) -> dict[str, Any]:
        public = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(self.key.public_key()))
        public.update(kid=self.kid, use="sig", alg="RS256")
        return {"keys": [public]}

    def id_token(self, **claims: Any) -> str:
        now = int(time.time())
        # Keycloak always sends auth_time; a test passes auth_time=None to leave it out.
        body = {"iss": ISSUER, "aud": CLIENT_ID, "iat": now, "exp": now + 300, "auth_time": now, **claims}
        body = {key: value for key, value in body.items() if value is not None}
        return jwt.encode(body, self.signing_key or self.key, algorithm="RS256", headers={"kid": self.kid})

    def authorize(self, *, subject: str, nonce: str, challenge: str, redirect_uri: str, **claims: Any) -> str:
        """Simulate the user signing in; returns the authorization code."""
        code = secrets.token_urlsafe(16)
        self.codes[code] = {"sub": subject, "nonce": nonce, "challenge": challenge, "redirect_uri": redirect_uri, **claims}
        return code

    def handler(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/.well-known/openid-configuration"):
            return httpx.Response(
                200,
                json={
                    "issuer": ISSUER,
                    "authorization_endpoint": ISSUER + "/protocol/openid-connect/auth",
                    "token_endpoint": ISSUER + "/protocol/openid-connect/token",
                    "jwks_uri": ISSUER + "/protocol/openid-connect/certs",
                    "end_session_endpoint": ISSUER + "/protocol/openid-connect/logout",
                },
            )
        if path.endswith("/certs"):
            return httpx.Response(200, json=self.jwks())
        if path.endswith("/token"):
            expected = "Basic " + base64.b64encode(f"{CLIENT_ID}:{CLIENT_SECRET}".encode()).decode()
            if request.headers.get("authorization") != expected:
                return httpx.Response(401, json={"error": "invalid_client"})
            form = {key: values[0] for key, values in parse_qs(request.content.decode()).items()}
            grant = self.codes.pop(form.get("code", ""), None)
            if grant is None or form.get("redirect_uri") != grant.pop("redirect_uri"):
                return httpx.Response(400, json={"error": "invalid_grant"})
            digest = hashlib.sha256(form.get("code_verifier", "").encode()).digest()
            if base64.urlsafe_b64encode(digest).rstrip(b"=").decode() != grant.pop("challenge"):
                return httpx.Response(400, json={"error": "invalid_grant"})
            claims = {**grant, **self.overrides}
            return httpx.Response(200, json={"id_token": self.id_token(**claims), "access_token": "opaque-access", "token_type": "Bearer"})
        return httpx.Response(404)

    def client_factory(self):
        return lambda: httpx.Client(transport=httpx.MockTransport(self.handler), timeout=5)

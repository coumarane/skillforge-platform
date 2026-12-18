"""Database-independent checks of redirect safety, PKCE and ID token validation."""

import time

import jwt
import pytest
from tests.oidc_fake import CLIENT_ID, CLIENT_SECRET, ISSUER, FakeProvider, new_key

from skillforge import identity
from skillforge.identity import LoginFailed, OidcProvider, pkce_challenge, safe_return_path


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, "/"),
        ("", "/"),
        ("/", "/"),
        ("/exam/invite?x=1", "/exam/invite?x=1"),
        ("//evil.test/", "/"),
        ("/\\evil.test", "/"),
        ("https://evil.test/", "/"),
        ("javascript:alert(1)", "/"),
        ("/ok\r\nSet-Cookie: x", "/"),
    ],
)
def test_return_path_is_same_origin_only(value, expected):
    assert safe_return_path(value) == expected


def test_pkce_matches_rfc_7636_example():
    assert pkce_challenge("dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk") == "E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM"


@pytest.fixture
def fake(monkeypatch):
    provider = FakeProvider()
    monkeypatch.setattr(identity, "http_client", provider.client_factory())
    return provider


@pytest.fixture
def oidc(fake):
    return OidcProvider(ISSUER, CLIENT_ID, CLIENT_SECRET)


def test_valid_token_is_accepted(fake, oidc):
    claims = oidc.validate_id_token(fake.id_token(sub="u1", nonce="n1"), nonce="n1")
    assert claims["sub"] == "u1"


@pytest.mark.parametrize(
    "claims",
    [
        {"aud": "another-client"},
        {"iss": "https://evil.test/realms/skillforge"},
        {"nonce": "different"},
        {"exp": int(time.time()) - 600},
    ],
)
def test_token_with_wrong_claims_is_rejected(fake, oidc, claims):
    token = fake.id_token(**{"sub": "u1", "nonce": "n1", **claims})
    with pytest.raises(LoginFailed):
        oidc.validate_id_token(token, nonce="n1")


def test_token_missing_nonce_is_rejected(fake, oidc):
    now = int(time.time())
    token = jwt.encode({"iss": ISSUER, "aud": CLIENT_ID, "sub": "u1", "iat": now, "exp": now + 60}, fake.key, algorithm="RS256", headers={"kid": fake.kid})
    with pytest.raises(LoginFailed):
        oidc.validate_id_token(token, nonce="n1")


def test_token_signed_by_another_key_is_rejected(fake, oidc):
    fake.signing_key = new_key()
    with pytest.raises(LoginFailed):
        oidc.validate_id_token(fake.id_token(sub="u1", nonce="n1"), nonce="n1")


def test_symmetric_and_unsigned_tokens_are_rejected(fake, oidc):
    now = int(time.time())
    body = {"iss": ISSUER, "aud": CLIENT_ID, "sub": "u1", "nonce": "n1", "iat": now, "exp": now + 60}
    hmac = jwt.encode(body, CLIENT_SECRET, algorithm="HS256", headers={"kid": fake.kid})
    unsigned = jwt.encode(body, None, algorithm="none", headers={"kid": fake.kid})
    for token in (hmac, unsigned):
        with pytest.raises(LoginFailed):
            oidc.validate_id_token(token, nonce="n1")


def test_authorization_url_requires_s256_pkce(fake, oidc):
    url = oidc.authorization_url(redirect_uri="http://127.0.0.1/cb", state="s", nonce="n", challenge="c")
    assert "code_challenge_method=S256" in url and "code_challenge=c" in url and "nonce=n" in url and "state=s" in url

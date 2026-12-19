def test_login_and_redeem_rate_limits(client, monkeypatch):
    from skillforge.config import get_settings

    monkeypatch.setenv("RATE_LIMIT_LOGIN_PER_MINUTE", "2")
    monkeypatch.setenv("RATE_LIMIT_REDEEM_PER_MINUTE", "2")
    get_settings.cache_clear()
    try:
        assert client.get("/api/v1/auth/login", follow_redirects=False).status_code in {302, 404}
        assert client.get("/api/v1/auth/login", follow_redirects=False).status_code in {302, 404}
        limited = client.get("/api/v1/auth/login", follow_redirects=False)
        assert limited.status_code == 429
        assert limited.json()["type"] == "urn:skillforge:problem:rate-limited"
        assert limited.json()["status"] == 429
        assert int(limited.headers["Retry-After"]) >= 1
        assert "token" not in limited.text

        token = "a" * 32
        first = client.post("/api/v1/invitations:redeem", json={"token": token})
        second = client.post("/api/v1/invitations:redeem", json={"token": token})
        third = client.post("/api/v1/invitations:redeem", json={"token": token})
        assert first.status_code != 429
        assert second.status_code != 429
        assert third.status_code == 429
        assert third.json()["type"] == "urn:skillforge:problem:rate-limited"
        assert token not in third.text
    finally:
        get_settings.cache_clear()

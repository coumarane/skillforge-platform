from skillforge.notifications.crypto import decrypt_token, encrypt_token


def test_invitation_token_round_trip(monkeypatch) -> None:
    monkeypatch.setenv("SKILLFORGE_SESSION_SECRET", "mail-test-secret-value")
    from skillforge.config import get_settings

    get_settings.cache_clear()
    cipher = encrypt_token("one-time-token")
    assert "one-time-token" not in cipher
    assert decrypt_token(cipher) == "one-time-token"
    get_settings.cache_clear()

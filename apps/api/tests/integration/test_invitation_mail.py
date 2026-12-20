import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import login

from skillforge.db import get_migration_engine
from skillforge.notifications.dispatch import dispatch_invitation_mail


def _window() -> dict[str, str]:
    now = datetime.now(UTC)
    return {
        "windowStart": (now - timedelta(minutes=5)).isoformat(),
        "windowEnd": (now + timedelta(hours=2)).isoformat(),
    }


def _invite(client: TestClient, email: str) -> dict:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"mail-{uuid4().hex[:8]}",
            "type": "single_choice",
            "title": "Primary key",
            "instructionsMarkdown": "Choose one.",
            "options": [{"id": "a", "markdown": "A"}, {"id": "b", "markdown": "B"}],
            "correctOptionIds": ["a"],
        },
    )
    version_id = created.json()["versionId"]
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Screening mail", "durationSeconds": 1800, **_window()},
    )
    invited = client.post("/api/v1/invitations", json={"eventId": event.json()["eventId"], "email": email})
    assert invited.status_code == 200, invited.text
    return invited.json()


def test_invitation_mail_hides_the_token_and_reaches_mailpit(client: TestClient, mailpit_api: str) -> None:
    invited = _invite(client, "mail.candidate@example.test")
    token = invited["token"]
    with get_migration_engine().begin() as connection:
        stored = connection.execute(text("SELECT token_hash FROM invitations")).scalars().all()
        notes = connection.execute(text("SELECT payload FROM notifications")).scalars().all()
        outbox = connection.execute(text("SELECT payload FROM outbox_messages WHERE event_type = 'notification.invitation'")).scalars().all()
    assert stored and all(token not in value for value in stored)
    assert all(token not in json.dumps(payload) for payload in notes)
    assert all(token not in json.dumps(payload) for payload in outbox)
    assert dispatch_invitation_mail() == 1
    import httpx

    messages = httpx.get(f"{mailpit_api}/api/v1/messages", timeout=5).json()
    match = next(item for item in messages["messages"] if "mail.candidate@example.test" in json.dumps(item))
    latest = httpx.get(f"{mailpit_api}/api/v1/message/{match['ID']}", timeout=5).json()
    body = latest.get("Text") or latest.get("Snippet") or ""
    assert "Acme" in body or "acme" in body.lower()
    assert "Screening mail" in body
    # Acme has not activated automatic deletion, so the mail states no retention period (issue #232).
    assert "Retention period" not in body
    assert "https://example.test/privacy" in body
    assert "will be scored" in body
    assert token in body
    with get_migration_engine().begin() as connection:
        after = connection.execute(text("SELECT payload FROM notifications")).scalars().all()
        published = connection.execute(text("SELECT payload FROM outbox_messages WHERE event_type = 'notification.invitation'")).scalars().all()
    assert all(token not in json.dumps(payload) for payload in after)
    assert all(token not in json.dumps(payload) for payload in published)
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": token})
    assert redeemed.status_code == 200, redeemed.text
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    assert client.get("/api/v1/candidates").status_code == 403
    replay = client.post("/api/v1/invitations:redeem", json={"token": token})
    assert replay.status_code == 404


def test_expired_invitation_creates_no_session(client: TestClient) -> None:
    invited = _invite(client, "expired.candidate@example.test")
    with get_migration_engine().begin() as connection:
        connection.execute(text("UPDATE invitations SET expires_at = now() - interval '1 minute'"))
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    failed = client.post("/api/v1/invitations:redeem", json={"token": invited["token"]})
    assert failed.status_code == 404
    assert "sf_session" not in failed.cookies


def test_a_failed_invitation_mail_logs_no_recipient_or_token(client: TestClient, monkeypatch) -> None:
    import io
    import logging

    from skillforge.logs import JsonFormatter
    from skillforge.notifications import dispatch

    invited = _invite(client, "log.candidate@example.test")
    token = invited["token"]

    def refuse(**kwargs: object) -> None:
        raise ConnectionError(f"smtp refused {kwargs.get('recipient')} {kwargs.get('link')}")

    monkeypatch.setattr(dispatch, "send_invitation", refuse)
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(JsonFormatter("worker"))
    logging.getLogger().addHandler(handler)
    try:
        assert dispatch_invitation_mail() == 0
    finally:
        logging.getLogger().removeHandler(handler)
    lines = [json.loads(line) for line in stream.getvalue().splitlines()]
    failure = next(line for line in lines if line["message"] == "outbox message failed")
    assert failure["event_type"] == "notification.invitation"
    assert failure["attempts"] == 1
    assert failure["error_type"] == "ConnectionError"
    assert "log.candidate@example.test" not in stream.getvalue()
    assert token not in stream.getvalue()

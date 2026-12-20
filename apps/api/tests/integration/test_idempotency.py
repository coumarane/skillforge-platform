from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import drain_evaluations, login

from skillforge.db import get_migration_engine


def _window() -> dict[str, str]:
    now = datetime.now(UTC)
    return {
        "windowStart": (now - timedelta(minutes=5)).isoformat(),
        "windowEnd": (now + timedelta(hours=2)).isoformat(),
    }


def _event(client: TestClient, slug: str) -> str:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": slug,
            "type": "single_choice",
            "title": "Primary key",
            "instructionsMarkdown": "Choose one.",
            "difficulty": "beginner",
            "options": [{"id": "a", "markdown": "A"}, {"id": "b", "markdown": "B"}],
            "correctOptionIds": ["a"],
        },
    )
    assert created.status_code == 200, created.text
    version_id = created.json()["versionId"]
    published = client.post(f"/api/v1/challenge-versions/{version_id}:publish")
    assert published.status_code == 200, published.text
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Screen", "durationSeconds": 1800, **_window()},
    )
    assert event.status_code == 200, event.text
    return event.json()["eventId"]


def _invitation_count() -> int:
    engine = get_migration_engine()
    try:
        with engine.connect() as connection:
            return int(connection.execute(text("SELECT count(*) FROM invitations")).scalar_one())
    finally:
        engine.dispose()


def test_invitation_replay_returns_the_first_response(client: TestClient) -> None:
    event_id = _event(client, "idem-replay")
    body = {"eventId": event_id, "email": "ada.lovelace@example.test", "displayName": "Ada Lovelace"}
    headers = {"idempotency-key": "invite-1"}
    first = client.post("/api/v1/invitations", json=body, headers=headers)
    second = client.post("/api/v1/invitations", json=body, headers=headers)
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert second.json() == first.json()
    assert _invitation_count() == 1


def test_invitation_key_reuse_with_a_different_body_is_rejected(client: TestClient) -> None:
    event_id = _event(client, "idem-reuse")
    headers = {"idempotency-key": "invite-2"}
    first = client.post(
        "/api/v1/invitations",
        json={"eventId": event_id, "email": "ada.lovelace@example.test", "displayName": "Ada Lovelace"},
        headers=headers,
    )
    assert first.status_code == 200, first.text
    reused = client.post(
        "/api/v1/invitations",
        json={"eventId": event_id, "email": "other.candidate@example.test", "displayName": "Other"},
        headers=headers,
    )
    assert reused.status_code == 422
    assert reused.json()["type"] == "urn:skillforge:problem:idempotency-key-reuse"
    assert _invitation_count() == 1


def test_missing_idempotency_key_still_creates(client: TestClient) -> None:
    event_id = _event(client, "idem-missing")
    created = client.post(
        "/api/v1/invitations",
        json={"eventId": event_id, "email": "grace.hopper@example.test", "displayName": "Grace Hopper"},
    )
    assert created.status_code == 200, created.text


def test_expired_key_can_start_a_new_action(client: TestClient) -> None:
    event_id = _event(client, "idem-expiry")
    headers = {"idempotency-key": "invite-expired"}
    first = client.post(
        "/api/v1/invitations",
        json={"eventId": event_id, "email": "ada.lovelace@example.test", "displayName": "Ada Lovelace"},
        headers=headers,
    )
    assert first.status_code == 200, first.text
    engine = get_migration_engine()
    try:
        with engine.begin() as connection:
            connection.execute(text("UPDATE idempotency_keys SET expires_at = now() - interval '1 minute'"))
    finally:
        engine.dispose()
    second = client.post(
        "/api/v1/invitations",
        json={"eventId": event_id, "email": "alan.turing@example.test", "displayName": "Alan Turing"},
        headers=headers,
    )
    assert second.status_code == 200, second.text
    assert second.json()["assignmentId"] != first.json()["assignmentId"]
    assert _invitation_count() == 2


def test_attempt_start_is_idempotent_for_the_candidate(client: TestClient) -> None:
    event_id = _event(client, "idem-attempt")
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event_id, "email": "ada.lovelace@example.test", "displayName": "Ada Lovelace"},
    )
    token = invited.json()["token"]
    assignment_id = invited.json()["assignmentId"]
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": token})
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    headers = {"idempotency-key": "attempt-1"}
    first = client.post("/api/v1/attempts", json={"assignmentId": assignment_id}, headers=headers)
    second = client.post("/api/v1/attempts", json={"assignmentId": assignment_id}, headers=headers)
    assert first.status_code == 200, first.text
    assert second.json() == first.json()


def test_submit_replay_returns_the_first_response(client: TestClient) -> None:
    event_id = _event(client, "idem-submit")
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event_id, "email": "ada.lovelace@example.test", "displayName": "Ada Lovelace"},
    )
    token = invited.json()["token"]
    assignment_id = invited.json()["assignmentId"]
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": token})
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": assignment_id})
    attempt_id = started.json()["attemptId"]
    view = client.get(f"/api/v1/attempts/{attempt_id}")
    item_id = view.json()["items"][0]["id"]
    saved = client.put(
        f"/api/v1/attempts/{attempt_id}/items/{item_id}/draft",
        json={"draft": {"optionId": "a"}, "draftVersion": view.json()["items"][0]["draftVersion"]},
    )
    assert saved.status_code == 200, saved.text
    headers = {"idempotency-key": "submit-1"}
    first = client.post(f"/api/v1/attempts/{attempt_id}:submit", headers=headers)
    second = client.post(f"/api/v1/attempts/{attempt_id}:submit", headers=headers)
    assert first.status_code == 200, first.text
    assert second.json() == first.json()
    assert first.json()["state"] == "submitted"
    assert "scoreTotal" not in first.json()


def test_report_publish_replay_returns_the_first_response(client: TestClient) -> None:
    event_id = _event(client, "idem-report")
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event_id, "email": "ada.lovelace@example.test", "displayName": "Ada Lovelace"},
    )
    token = invited.json()["token"]
    assignment_id = invited.json()["assignmentId"]
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": token})
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": assignment_id})
    attempt_id = started.json()["attemptId"]
    view = client.get(f"/api/v1/attempts/{attempt_id}")
    item_id = view.json()["items"][0]["id"]
    saved = client.put(
        f"/api/v1/attempts/{attempt_id}/items/{item_id}/draft",
        json={"draft": {"optionId": "a"}, "draftVersion": view.json()["items"][0]["draftVersion"]},
    )
    assert saved.status_code == 200, saved.text
    submitted = client.post(f"/api/v1/attempts/{attempt_id}:submit")
    assert submitted.status_code == 200, submitted.text
    drain_evaluations()
    login(client, "recruiter@acme.test")
    headers = {"idempotency-key": "report-1"}
    first = client.post(f"/api/v1/attempts/{attempt_id}/report:publish", headers=headers)
    second = client.post(f"/api/v1/attempts/{attempt_id}/report:publish", headers=headers)
    assert first.status_code == 200, first.text
    assert second.json() == first.json()


def test_concurrent_invitation_requests_with_one_key_create_once(client: TestClient) -> None:
    event_id = _event(client, "idem-concurrent")
    body = {"eventId": event_id, "email": "alan.turing@example.test", "displayName": "Alan Turing"}
    headers = {"idempotency-key": "invite-concurrent", "x-csrf-token": client.headers["x-csrf-token"]}
    cookies = client.cookies

    def send() -> dict:
        with TestClient(client.app) as threaded:
            threaded.cookies.update(cookies)
            response = threaded.post("/api/v1/invitations", json=body, headers=headers)
            return {"status": response.status_code, "body": response.json()}

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: send(), range(2)))
    assert {item["status"] for item in results} == {200}
    assert results[0]["body"]["assignmentId"] == results[1]["body"]["assignmentId"]
    assert _invitation_count() == 1

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import join_organization, login

from skillforge.db import get_migration_engine


def _window() -> dict[str, str]:
    now = datetime.now(UTC)
    return {
        "windowStart": (now - timedelta(minutes=5)).isoformat(),
        "windowEnd": (now + timedelta(hours=2)).isoformat(),
    }


def _publish_choice(client: TestClient) -> str:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"cancel-{uuid4().hex[:8]}",
            "type": "single_choice",
            "title": "Primary key",
            "instructionsMarkdown": "Choose one.",
            "options": [{"id": "a", "markdown": "A"}, {"id": "b", "markdown": "B"}],
            "correctOptionIds": ["a"],
        },
    )
    version_id = created.json()["versionId"]
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    return version_id


def _open_event(client: TestClient) -> str:
    version_id = _publish_choice(client)
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Cancel", "durationSeconds": 1800, **_window()},
    )
    assert event.status_code == 200, event.text
    return event.json()["eventId"]


def _invite_and_start(client: TestClient, event_id: str) -> dict[str, str]:
    login(client, "recruiter@acme.test")
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event_id, "email": f"cancel-{uuid4().hex[:8]}@example.test", "displayName": "Cancel"},
    )
    assert invited.status_code == 200, invited.text
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    assert redeemed.status_code == 200, redeemed.text
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
    assert started.status_code == 200, started.text
    return {"attemptId": started.json()["attemptId"], "assignmentId": invited.json()["assignmentId"]}


def test_cancel_keeps_submitted_attempts_and_blocks_new_starts(client: TestClient) -> None:
    event_id = _open_event(client)
    submitted = _invite_and_start(client, event_id)
    item = client.get(f"/api/v1/attempts/{submitted['attemptId']}").json()["items"][0]
    saved = client.put(
        f"/api/v1/attempts/{submitted['attemptId']}/items/{item['id']}/draft",
        json={"draft": {"optionId": "a"}, "draftVersion": item["draftVersion"]},
    )
    assert saved.status_code == 200, saved.text
    assert client.post(f"/api/v1/attempts/{submitted['attemptId']}:submit").status_code == 200
    pending_event = event_id
    login(client, "recruiter@acme.test")
    pending = client.post(
        "/api/v1/invitations",
        json={"eventId": pending_event, "email": f"pending-{uuid4().hex[:8]}@example.test", "displayName": "Pending"},
    )
    assert pending.status_code == 200, pending.text
    cancelled = client.post(f"/api/v1/events/{event_id}:cancel", json={"cancelInProgress": False})
    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"
    login(client, "recruiter@acme.test")
    readable = client.get(f"/api/v1/attempts/{submitted['attemptId']}")
    assert readable.status_code == 200, readable.text
    assert readable.json()["state"] in {"submitted", "evaluating", "evaluated"}
    blocked_invite = client.post(
        "/api/v1/invitations",
        json={"eventId": event_id, "email": f"late-{uuid4().hex[:8]}@example.test", "displayName": "Late"},
    )
    assert blocked_invite.status_code == 409, blocked_invite.text
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": pending.json()["token"]})
    if redeemed.status_code == 200:
        client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
        started = client.post("/api/v1/attempts", json={"assignmentId": pending.json()["assignmentId"]})
        assert started.status_code == 409, started.text
    with get_migration_engine().begin() as connection:
        remaining = connection.execute(
            text("SELECT count(*) FROM attempts WHERE id = :id"),
            {"id": UUID(submitted["attemptId"])},
        ).scalar_one()
        audit = connection.execute(
            text("SELECT action FROM audit_events WHERE resource_id = :id AND action = 'assessment.cancel'"),
            {"id": event_id},
        ).scalar_one()
    assert remaining == 1
    assert audit == "assessment.cancel"


def test_cancel_requires_confirmation_for_in_progress_attempts(client: TestClient) -> None:
    event_id = _open_event(client)
    started = _invite_and_start(client, event_id)
    login(client, "recruiter@acme.test")
    refused = client.post(f"/api/v1/events/{event_id}:cancel", json={"cancelInProgress": False})
    assert refused.status_code == 409, refused.text
    confirmed = client.post(f"/api/v1/events/{event_id}:cancel", json={"cancelInProgress": True})
    assert confirmed.status_code == 200, confirmed.text
    with get_migration_engine().begin() as connection:
        state = connection.execute(
            text("SELECT state FROM attempts WHERE id = :id"),
            {"id": UUID(started["attemptId"])},
        ).scalar_one()
    assert state == "cancelled"


def test_reschedule_updates_the_window(client: TestClient) -> None:
    event_id = _open_event(client)
    login(client, "recruiter@acme.test")
    now = datetime.now(UTC)
    moved = client.post(
        f"/api/v1/events/{event_id}:reschedule",
        json={
            "windowStart": (now + timedelta(hours=1)).isoformat(),
            "windowEnd": (now + timedelta(hours=3)).isoformat(),
        },
    )
    assert moved.status_code == 200, moved.text
    fetched = client.get(f"/api/v1/events/{event_id}")
    assert fetched.json()["windowStart"] == moved.json()["windowStart"]


def test_foreign_event_cancel_is_hidden(client: TestClient) -> None:
    event_id = _open_event(client)
    join_organization("recruiter@acme.test", "globex", "recruiter")
    login(client, "recruiter@acme.test")
    with get_migration_engine().begin() as connection:
        globex_id = str(connection.execute(text("SELECT id FROM organizations WHERE slug = 'globex'")).scalar_one())
    assert client.post("/api/v1/me/organization", json={"organizationId": globex_id}).status_code == 200
    hidden = client.post(f"/api/v1/events/{event_id}:cancel", json={"cancelInProgress": False})
    assert hidden.status_code == 404, hidden.text

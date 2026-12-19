from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import login

from skillforge.db import get_migration_engine


def _window() -> dict[str, str]:
    now = datetime.now(UTC)
    return {
        "windowStart": (now - timedelta(minutes=5)).isoformat(),
        "windowEnd": (now + timedelta(hours=2)).isoformat(),
    }


def _start_attempt(client: TestClient) -> tuple[str, dict]:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"snap-{uuid4().hex[:8]}",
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
        json={"challengeVersionId": version_id, "title": "Snapshot", "durationSeconds": 1800, **_window()},
    )
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event.json()["eventId"], "email": f"snap-{uuid4().hex[:8]}@example.test", "displayName": "Snap"},
    )
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
    assert started.status_code == 200, started.text
    view = client.get(f"/api/v1/attempts/{started.json()['attemptId']}")
    assert view.status_code == 200, view.text
    return started.json()["attemptId"], view.json()


def test_snapshot_reload_and_stale_draft_conflict(client: TestClient) -> None:
    attempt_id, view = _start_attempt(client)
    item = view["items"][0]
    saved = client.put(
        f"/api/v1/attempts/{attempt_id}/items/{item['id']}/draft",
        json={"draft": {"optionId": "a"}, "draftVersion": item["draftVersion"]},
    )
    assert saved.status_code == 200, saved.text
    reloaded = client.get(f"/api/v1/attempts/{attempt_id}")
    assert reloaded.status_code == 200, reloaded.text
    body = reloaded.json()
    assert body["items"][0]["draft"] == {"optionId": "a"}
    assert body["items"][0]["draftVersion"] == saved.json()["draftVersion"]
    deadline = datetime.fromisoformat(body["serverDeadlineAt"])
    server_now = datetime.fromisoformat(body["serverNow"])
    remaining = (deadline - server_now).total_seconds()
    assert 1700 <= remaining <= 1800
    stale = client.put(
        f"/api/v1/attempts/{attempt_id}/items/{item['id']}/draft",
        json={"draft": {"optionId": "b"}, "draftVersion": item["draftVersion"]},
    )
    assert stale.status_code == 409, stale.text
    assert stale.json()["type"] == "urn:skillforge:problem:conflict"
    still = client.get(f"/api/v1/attempts/{attempt_id}").json()
    assert still["items"][0]["draft"] == {"optionId": "a"}

    with get_migration_engine().begin() as connection:
        snapshot = connection.execute(
            text("SELECT snapshot FROM attempts WHERE id = :id"),
            {"id": UUID(attempt_id)},
        ).scalar_one()
    assert snapshot["durationSeconds"] == 1800
    frozen = snapshot["items"][0]
    assert frozen["challengeVersionId"]
    assert frozen["weight"] == 1
    assert frozen["contentDigest"]
    assert frozen["criteria"]
    assert "correctOptionIds" not in str(snapshot)

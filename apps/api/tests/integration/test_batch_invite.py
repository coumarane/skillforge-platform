"""Batch invitations keep successful rows when one address fails."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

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


def _open_event(client: TestClient) -> str:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"batch-{uuid4().hex[:8]}",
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
        json={"challengeVersionId": version_id, "title": "Batch", "durationSeconds": 1800, **_window()},
    )
    assert event.status_code == 200, event.text
    return event.json()["eventId"]


def test_batch_invite_keeps_successful_rows_and_isolates_candidates(client: TestClient) -> None:
    event_id = _open_event(client)
    first = f"batch-one-{uuid4().hex[:8]}@example.test"
    second = f"batch-two-{uuid4().hex[:8]}@example.test"
    invited = client.post(
        "/api/v1/invitations:batch",
        json={
            "eventId": event_id,
            "rows": [
                {"email": first, "displayName": "One"},
                {"email": "not-an-email", "displayName": "Bad"},
                {"email": second, "displayName": "Two"},
                {"email": first, "displayName": "Duplicate"},
            ],
        },
    )
    assert invited.status_code == 200, invited.text
    results = invited.json()["results"]
    assert [row["status"] for row in results] == ["invited", "failed", "invited", "failed"]
    assignment_ids = [row["assignmentId"] for row in results if row["status"] == "invited"]
    assert len(assignment_ids) == 2
    assert assignment_ids[0] != assignment_ids[1]
    with get_migration_engine().begin() as connection:
        stored = connection.execute(
            text("SELECT count(*) FROM assignments WHERE event_id = :id"),
            {"id": event_id},
        ).scalar_one()
    assert stored == 2

    tokens = [row["token"] for row in results if row["status"] == "invited"]
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": tokens[0]})
    assert redeemed.status_code == 200, redeemed.text
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": assignment_ids[0]})
    assert started.status_code == 200, started.text
    foreign = client.post("/api/v1/attempts", json={"assignmentId": assignment_ids[1]})
    assert foreign.status_code == 404

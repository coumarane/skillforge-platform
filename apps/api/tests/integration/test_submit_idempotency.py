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


def _started_attempt(client: TestClient) -> str:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"submit-{uuid4().hex[:8]}",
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
        json={"challengeVersionId": version_id, "title": "Submit", "durationSeconds": 1800, **_window()},
    )
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event.json()["eventId"], "email": f"submit-{uuid4().hex[:8]}@example.test", "displayName": "Submit"},
    )
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
    assert started.status_code == 200, started.text
    attempt_id = started.json()["attemptId"]
    view = client.get(f"/api/v1/attempts/{attempt_id}").json()
    saved = client.put(
        f"/api/v1/attempts/{attempt_id}/items/{view['items'][0]['id']}/draft",
        json={"draft": {"optionId": "a"}, "draftVersion": view["items"][0]["draftVersion"]},
    )
    assert saved.status_code == 200, saved.text
    return attempt_id


def test_second_submit_does_not_create_another_attempt_or_submission(client: TestClient) -> None:
    attempt_id = _started_attempt(client)
    first = client.post(f"/api/v1/attempts/{attempt_id}:submit", headers={"idempotency-key": "submit-once"})
    replay = client.post(f"/api/v1/attempts/{attempt_id}:submit", headers={"idempotency-key": "submit-once"})
    again = client.post(f"/api/v1/attempts/{attempt_id}:submit")
    assert first.status_code == 200, first.text
    assert replay.status_code == 200, replay.text
    assert replay.json() == first.json()
    assert again.status_code == 200, again.text
    assert again.json()["replayed"] is True
    with get_migration_engine().begin() as connection:
        attempts = connection.execute(
            text("SELECT count(*) FROM attempts WHERE id = :id"),
            {"id": UUID(attempt_id)},
        ).scalar_one()
        submissions = connection.execute(
            text(
                """
                SELECT count(*) FROM submissions s
                JOIN attempt_items i ON i.id = s.attempt_item_id
                WHERE i.attempt_id = :id
                """
            ),
            {"id": UUID(attempt_id)},
        ).scalar_one()
    assert attempts == 1
    assert submissions == 1

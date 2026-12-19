from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import login

from skillforge.db import get_migration_engine
from skillforge.services import expire_due_attempts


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
            "slug": f"expiry-{uuid4().hex[:8]}",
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


def _start_attempt(client: TestClient, version_id: str) -> dict[str, str]:
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Expiry", "durationSeconds": 1800, **_window()},
    )
    assert event.status_code == 200, event.text
    invited = client.post(
        "/api/v1/invitations",
        json={
            "eventId": event.json()["eventId"],
            "email": f"expiry-{uuid4().hex[:8]}@example.test",
            "displayName": "Expiry",
        },
    )
    assert invited.status_code == 200, invited.text
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    assert redeemed.status_code == 200, redeemed.text
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
    assert started.status_code == 200, started.text
    return {
        "attemptId": started.json()["attemptId"],
        "assignmentId": invited.json()["assignmentId"],
    }


def _states(attempt_id: str, assignment_id: str) -> tuple[str, str]:
    with get_migration_engine().begin() as connection:
        attempt = connection.execute(text("SELECT state FROM attempts WHERE id = :id"), {"id": UUID(attempt_id)}).scalar_one()
        assignment = connection.execute(
            text("SELECT status FROM assignments WHERE id = :id"),
            {"id": UUID(assignment_id)},
        ).scalar_one()
    return attempt, assignment


def test_due_attempt_expires_exactly_once(client: TestClient) -> None:
    started = _start_attempt(client, _publish_choice(client))
    with get_migration_engine().begin() as connection:
        connection.execute(
            text("UPDATE attempts SET server_deadline_at = now() - interval '1 minute' WHERE id = :id"),
            {"id": UUID(started["attemptId"])},
        )
    assert expire_due_attempts() == 1
    assert _states(started["attemptId"], started["assignmentId"]) == ("expired", "expired")
    assert expire_due_attempts() == 0
    assert _states(started["attemptId"], started["assignmentId"]) == ("expired", "expired")
    view = client.get(f"/api/v1/attempts/{started['attemptId']}")
    assert view.status_code == 200, view.text
    assert view.json()["state"] == "expired"


def test_submitted_attempt_is_not_expired_by_the_sweep(client: TestClient) -> None:
    started = _start_attempt(client, _publish_choice(client))
    item = client.get(f"/api/v1/attempts/{started['attemptId']}").json()["items"][0]
    saved = client.put(
        f"/api/v1/attempts/{started['attemptId']}/items/{item['id']}/draft",
        json={"draft": {"optionId": "a"}, "draftVersion": item["draftVersion"]},
    )
    assert saved.status_code == 200, saved.text
    submitted = client.post(f"/api/v1/attempts/{started['attemptId']}:submit")
    assert submitted.status_code == 200, submitted.text
    with get_migration_engine().begin() as connection:
        connection.execute(
            text("UPDATE attempts SET server_deadline_at = now() - interval '1 minute' WHERE id = :id"),
            {"id": UUID(started["attemptId"])},
        )
    before = _states(started["attemptId"], started["assignmentId"])
    assert before[0] in {"submitted", "evaluating", "evaluated"}
    assert expire_due_attempts() == 0
    assert _states(started["attemptId"], started["assignmentId"]) == before

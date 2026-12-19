from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from tests.helpers import login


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
            "slug": f"asg-{uuid4().hex[:8]}",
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


def _invite(client: TestClient, event_id: str, email: str) -> dict[str, str]:
    login(client, "recruiter@acme.test")
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event_id, "email": email, "displayName": email.split("@")[0]},
    )
    assert invited.status_code == 200, invited.text
    return {"token": invited.json()["token"], "assignmentId": invited.json()["assignmentId"]}


def _redeem(client: TestClient, token: str) -> None:
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": token})
    assert redeemed.status_code == 200, redeemed.text
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]


def test_one_candidate_cannot_open_another_assignment(client: TestClient) -> None:
    version_id = _publish_choice(client)
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Shared event", "durationSeconds": 1800, **_window()},
    )
    assert event.status_code == 200, event.text
    first = _invite(client, event.json()["eventId"], f"one-{uuid4().hex[:8]}@example.test")
    second = _invite(client, event.json()["eventId"], f"two-{uuid4().hex[:8]}@example.test")
    assert first["assignmentId"] != second["assignmentId"]

    _redeem(client, first["token"])
    started = client.post("/api/v1/attempts", json={"assignmentId": first["assignmentId"]})
    assert started.status_code == 200, started.text
    foreign_start = client.post("/api/v1/attempts", json={"assignmentId": second["assignmentId"]})
    assert foreign_start.status_code == 404, foreign_start.text

    _redeem(client, second["token"])
    other = client.post("/api/v1/attempts", json={"assignmentId": second["assignmentId"]})
    assert other.status_code == 200, other.text
    hidden = client.get(f"/api/v1/attempts/{started.json()['attemptId']}")
    assert hidden.status_code == 404, hidden.text

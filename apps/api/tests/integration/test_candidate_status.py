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


def _published_event(client: TestClient) -> str:
    login(client, "author@acme.test")
    challenge = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"status-{uuid4().hex[:8]}",
            "type": "single_choice",
            "title": "Primary key",
            "options": [{"id": "a", "markdown": "A"}, {"id": "b", "markdown": "B"}],
            "correctOptionIds": ["a"],
        },
    )
    version_id = challenge.json()["versionId"]
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Screen", "durationSeconds": 1800, **_window()},
    )
    assert event.status_code == 200, event.text
    return event.json()["eventId"]


def test_illegal_transition_is_409_and_withdrawn_cannot_start(client: TestClient) -> None:
    login(client, "recruiter@acme.test")
    created = client.post("/api/v1/candidates", json={"email": "withdrawn@example.test", "displayName": "Withdrawn"})
    candidate_id = created.json()["id"]
    archived_too_soon = client.post(f"/api/v1/candidates/{candidate_id}:archive")
    withdrawn = client.post(f"/api/v1/candidates/{candidate_id}:withdraw")
    assert withdrawn.status_code == 200, withdrawn.text
    assert withdrawn.json()["status"] == "withdrawn"
    illegal = client.post(f"/api/v1/candidates/{candidate_id}:withdraw")
    assert archived_too_soon.status_code == 409, archived_too_soon.text
    assert illegal.status_code == 409, illegal.text
    event_id = _published_event(client)
    invited = client.post("/api/v1/invitations", json={"eventId": event_id, "email": "withdrawn@example.test"})
    assert invited.status_code == 409, invited.text

    login(client, "recruiter@acme.test")
    active = client.post("/api/v1/candidates", json={"email": "active-then-withdrawn@example.test", "displayName": "Active"})
    event_id = _published_event(client)
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event_id, "email": "active-then-withdrawn@example.test", "displayName": "Active"},
    )
    assert invited.status_code == 200, invited.text
    token = invited.json()["token"]
    assignment_id = invited.json()["assignmentId"]
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": token})
    assert redeemed.status_code == 200, redeemed.text
    login(client, "recruiter@acme.test")
    withdrawn = client.post(f"/api/v1/candidates/{active.json()['id']}:withdraw")
    assert withdrawn.status_code == 200, withdrawn.text
    client.cookies.clear()
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    client.cookies.set("sf_session", redeemed.cookies["sf_session"])
    started = client.post("/api/v1/attempts", json={"assignmentId": assignment_id})
    assert started.status_code == 409, started.text
    archived = None
    login(client, "recruiter@acme.test")
    archived = client.post(f"/api/v1/candidates/{active.json()['id']}:archive")
    assert archived.status_code == 200, archived.text
    assert archived.json()["status"] == "archived"

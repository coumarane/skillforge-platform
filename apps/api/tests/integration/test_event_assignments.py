"""Event assignment lists stay inside the organization and omit candidate emails."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from tests.helpers import join_organization, login


def _window() -> dict[str, str]:
    now = datetime.now(UTC)
    return {
        "windowStart": (now - timedelta(minutes=5)).isoformat(),
        "windowEnd": (now + timedelta(hours=2)).isoformat(),
    }


def _published_rubric(client: TestClient, slug: str) -> str:
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": slug,
            "type": "free_text",
            "title": "Write-up",
            "instructionsMarkdown": "Describe the failure.",
            "criteria": [{"key": "clarity", "name": "Clarity", "weight": "1", "maxScore": "5"}],
        },
    )
    assert created.status_code == 200, created.text
    version_id = created.json()["versionId"]
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    return version_id


def test_interviewer_lists_assignments_without_email(client: TestClient) -> None:
    login(client, "author@acme.test")
    version_id = _published_rubric(client, f"asg-{uuid4().hex[:8]}")
    login(client, "recruiter@acme.test")
    event = client.post("/api/v1/events", json={"challengeVersionId": version_id, "title": "Write-up", "durationSeconds": 1800, **_window()})
    assert event.status_code == 200, event.text
    event_id = event.json()["eventId"]
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event_id, "email": "listed-candidate@example.test", "displayName": "Listed Candidate"},
    )
    assert invited.status_code == 200, invited.text

    login(client, "interviewer@acme.test")
    listed = client.get(f"/api/v1/events/{event_id}/assignments")
    assert listed.status_code == 200, listed.text
    rows = listed.json()["data"]
    assert len(rows) == 1
    assert rows[0]["id"] == invited.json()["assignmentId"]
    assert rows[0]["displayName"] == "Listed Candidate"
    assert rows[0]["attemptId"] is None
    assert rows[0]["accommodationSeconds"] == 0
    assert "email" not in listed.text
    assert "listed-candidate@example.test" not in listed.text
    assert "correctOptionIds" not in listed.text


def test_candidate_and_other_organization_cannot_list_assignments(client: TestClient) -> None:
    login(client, "author@acme.test")
    version_id = _published_rubric(client, f"asg-iso-{uuid4().hex[:8]}")
    login(client, "recruiter@acme.test")
    event = client.post("/api/v1/events", json={"challengeVersionId": version_id, "title": "Isolated", "durationSeconds": 1800, **_window()})
    event_id = event.json()["eventId"]
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event_id, "email": "iso-candidate@example.test", "displayName": "Iso"},
    )
    token = invited.json()["token"]

    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": token})
    assert redeemed.status_code == 200, redeemed.text
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    assert client.get(f"/api/v1/events/{event_id}/assignments").status_code in {403, 404}

    globex = join_organization("recruiter@acme.test", "globex", "recruiter")
    login(client, "recruiter@acme.test")
    assert client.post("/api/v1/me/organization", json={"organizationId": globex}).status_code == 200
    assert client.get(f"/api/v1/events/{event_id}/assignments").status_code == 404

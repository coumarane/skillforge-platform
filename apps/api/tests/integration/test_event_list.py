"""Event list and open stay inside the active organization."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from tests.helpers import join_organization, login


def _published(client: TestClient, slug: str) -> str:
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": slug,
            "type": "single_choice",
            "title": slug,
            "instructionsMarkdown": "Choose one.",
            "options": [{"id": "a", "markdown": "A"}, {"id": "b", "markdown": "B"}],
            "correctOptionIds": ["a"],
        },
    )
    assert created.status_code == 200, created.text
    version_id = created.json()["versionId"]
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    return version_id


def test_recruiter_lists_events_and_can_open_a_scheduled_window(client: TestClient) -> None:
    login(client, "author@acme.test")
    first = _published(client, f"evt-a-{uuid4().hex[:8]}")
    second = _published(client, f"evt-b-{uuid4().hex[:8]}")
    login(client, "recruiter@acme.test")
    template = client.post("/api/v1/assessments", json={"title": "Two items", "durationSeconds": 1800})
    assert template.status_code == 200, template.text
    assessment_id = template.json()["id"]
    assert client.post(f"/api/v1/assessments/{assessment_id}/items", json={"challengeVersionId": first, "weight": 1}).status_code == 200
    added = client.post(f"/api/v1/assessments/{assessment_id}/items", json={"challengeVersionId": second, "weight": 1})
    assert added.status_code == 200, added.text
    assert len(added.json()["items"]) == 2
    now = datetime.now(UTC)
    created = client.post(
        "/api/v1/events",
        json={
            "assessmentId": assessment_id,
            "durationSeconds": 1800,
            "windowStart": (now - timedelta(minutes=5)).isoformat(),
            "windowEnd": (now + timedelta(hours=2)).isoformat(),
        },
    )
    assert created.status_code == 200, created.text
    event_id = created.json()["eventId"]
    listed = client.get("/api/v1/events")
    assert listed.status_code == 200, listed.text
    assert any(row["id"] == event_id and row["status"] == "open" for row in listed.json()["data"])
    opened = client.post(f"/api/v1/events/{event_id}:open")
    assert opened.status_code == 200, opened.text
    assert opened.json()["status"] == "open"


def test_other_organization_cannot_list_or_open_the_event(client: TestClient) -> None:
    login(client, "author@acme.test")
    version_id = _published(client, f"evt-iso-{uuid4().hex[:8]}")
    login(client, "recruiter@acme.test")
    template = client.post("/api/v1/assessments", json={"title": "Isolated", "durationSeconds": 1800})
    assessment_id = template.json()["id"]
    assert client.post(f"/api/v1/assessments/{assessment_id}/items", json={"challengeVersionId": version_id, "weight": 1}).status_code == 200
    now = datetime.now(UTC)
    created = client.post(
        "/api/v1/events",
        json={
            "assessmentId": assessment_id,
            "windowStart": now.isoformat(),
            "windowEnd": (now + timedelta(hours=1)).isoformat(),
        },
    )
    event_id = created.json()["eventId"]
    globex = join_organization("recruiter@acme.test", "globex", "recruiter")
    login(client, "recruiter@acme.test")
    assert client.post("/api/v1/me/organization", json={"organizationId": globex}).status_code == 200
    listed = client.get("/api/v1/events")
    assert listed.status_code == 200
    assert event_id not in listed.text
    assert client.get(f"/api/v1/events/{event_id}").status_code == 404
    assert client.post(f"/api/v1/events/{event_id}:open").status_code == 404

"""A second invitation for a candidate already assigned on one event is a conflict."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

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


def _open_event(client: TestClient, title: str) -> str:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"dup-{uuid4().hex[:8]}",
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
        json={"challengeVersionId": version_id, "title": title, "durationSeconds": 1800, **_window()},
    )
    assert event.status_code == 200, event.text
    return event.json()["eventId"]


def test_duplicate_invitation_on_the_same_event_is_409(client: TestClient) -> None:
    event_id = _open_event(client, "Duplicate")
    email = f"dup-{uuid4().hex[:8]}@example.test"
    first = client.post(
        "/api/v1/invitations",
        json={"eventId": event_id, "email": email, "accommodationSeconds": 0},
    )
    assert first.status_code == 200, first.text
    assignment_id = first.json()["assignmentId"]
    candidate_id = first.json()["candidateId"]

    second = client.post(
        "/api/v1/invitations",
        json={"eventId": event_id, "email": email, "accommodationSeconds": 900},
    )
    assert second.status_code == 409, second.text
    assert second.json()["type"] == "urn:skillforge:problem:conflict"

    listed = client.get(f"/api/v1/events/{event_id}/assignments")
    assert listed.status_code == 200, listed.text
    rows = listed.json()["data"]
    assert len(rows) == 1
    assert rows[0]["id"] == assignment_id
    assert rows[0]["candidateId"] == candidate_id
    assert rows[0]["accommodationSeconds"] == 0
    with get_migration_engine().begin() as connection:
        stored = connection.execute(
            text("SELECT count(*) FROM assignments WHERE event_id = :id"),
            {"id": event_id},
        ).scalar_one()
        invitations = connection.execute(
            text(
                """
                SELECT count(*) FROM invitations
                WHERE assignment_id = :assignment_id
                """
            ),
            {"assignment_id": assignment_id},
        ).scalar_one()
    assert stored == 1
    assert invitations == 1

    batch = client.post(
        "/api/v1/invitations:batch",
        json={"eventId": event_id, "rows": [{"email": email, "displayName": "Again"}]},
    )
    assert batch.status_code == 200, batch.text
    assert batch.json()["results"][0]["status"] == "failed"

    other_event = _open_event(client, "Second window")
    again = client.post("/api/v1/invitations", json={"eventId": other_event, "email": email})
    assert again.status_code == 200, again.text
    assert again.json()["assignmentId"] != assignment_id


def test_a_second_organization_cannot_invite_on_a_foreign_event(client: TestClient) -> None:
    event_id = _open_event(client, "Foreign")
    globex = join_organization("recruiter@acme.test", "globex", "recruiter")
    login(client, "recruiter@acme.test")
    chosen = client.post("/api/v1/me/organization", json={"organizationId": globex})
    assert chosen.status_code == 200, chosen.text
    hidden = client.post(
        "/api/v1/invitations",
        json={"eventId": event_id, "email": f"hidden-{uuid4().hex[:8]}@example.test"},
    )
    assert hidden.status_code == 404

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import join_organization, login

from skillforge.db import get_migration_engine


def _publish_choice(client: TestClient) -> str:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"win-{uuid4().hex[:8]}",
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


def _invite_and_redeem(client: TestClient, event_id: str, email: str) -> str:
    login(client, "recruiter@acme.test")
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event_id, "email": email, "displayName": "Window Candidate"},
    )
    assert invited.status_code == 200, invited.text
    assignment_id = invited.json()["assignmentId"]
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    assert redeemed.status_code == 200, redeemed.text
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    return assignment_id


def test_start_outside_the_window_is_rejected(client: TestClient) -> None:
    version_id = _publish_choice(client)
    login(client, "recruiter@acme.test")
    now = datetime.now(UTC)
    future = client.post(
        "/api/v1/events",
        json={
            "challengeVersionId": version_id,
            "title": "Future window",
            "mode": "asynchronous",
            "windowStart": (now + timedelta(hours=1)).isoformat(),
            "windowEnd": (now + timedelta(hours=2)).isoformat(),
        },
    )
    assert future.status_code == 200, future.text
    assert future.json()["mode"] == "asynchronous"
    assignment_id = _invite_and_redeem(client, future.json()["eventId"], f"before-{uuid4().hex[:8]}@example.test")
    before = client.post("/api/v1/attempts", json={"assignmentId": assignment_id})
    assert before.status_code == 409, before.text

    login(client, "recruiter@acme.test")
    past = client.post(
        "/api/v1/events",
        json={
            "challengeVersionId": version_id,
            "title": "Past window",
            "windowStart": (now - timedelta(hours=2)).isoformat(),
            "windowEnd": (now - timedelta(hours=1)).isoformat(),
        },
    )
    assert past.status_code == 200, past.text
    assignment_id = _invite_and_redeem(client, past.json()["eventId"], f"after-{uuid4().hex[:8]}@example.test")
    after = client.post("/api/v1/attempts", json={"assignmentId": assignment_id})
    assert after.status_code == 409, after.text


def test_live_mode_is_recorded_without_enabling_observation(client: TestClient) -> None:
    version_id = _publish_choice(client)
    login(client, "recruiter@acme.test")
    template = client.post("/api/v1/assessments", json={"title": "Live screen", "durationSeconds": 1800})
    added = client.post(
        f"/api/v1/assessments/{template.json()['id']}/items",
        json={"challengeVersionId": version_id, "weight": 1},
    )
    assert added.status_code == 200, added.text
    now = datetime.now(UTC)
    event = client.post(
        "/api/v1/events",
        json={
            "assessmentId": template.json()["id"],
            "mode": "live",
            "windowStart": (now - timedelta(minutes=5)).isoformat(),
            "windowEnd": (now + timedelta(hours=2)).isoformat(),
        },
    )
    assert event.status_code == 200, event.text
    assert event.json()["mode"] == "live"
    fetched = client.get(f"/api/v1/events/{event.json()['eventId']}")
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["mode"] == "live"
    assignment_id = _invite_and_redeem(client, event.json()["eventId"], f"live-{uuid4().hex[:8]}@example.test")
    started = client.post("/api/v1/attempts", json={"assignmentId": assignment_id})
    assert started.status_code == 200, started.text
    view = client.get(f"/api/v1/attempts/{started.json()['attemptId']}")
    assert view.status_code == 200, view.text
    assert view.json()["observationEnabled"] is False


def test_another_organization_cannot_read_an_event(client: TestClient) -> None:
    version_id = _publish_choice(client)
    login(client, "recruiter@acme.test")
    now = datetime.now(UTC)
    event = client.post(
        "/api/v1/events",
        json={
            "challengeVersionId": version_id,
            "title": "Hidden event",
            "windowStart": (now - timedelta(minutes=5)).isoformat(),
            "windowEnd": (now + timedelta(hours=1)).isoformat(),
        },
    )
    event_id = event.json()["eventId"]
    assessment_id = client.get(f"/api/v1/events/{event_id}").json()["assessmentId"]
    join_organization("recruiter@acme.test", "globex", "recruiter")
    login(client, "recruiter@acme.test")
    with get_migration_engine().begin() as connection:
        globex_id = str(connection.execute(text("SELECT id FROM organizations WHERE slug = 'globex'")).scalar_one())
    chosen = client.post("/api/v1/me/organization", json={"organizationId": globex_id})
    assert chosen.status_code == 200
    hidden = client.get(f"/api/v1/events/{event_id}")
    assert hidden.status_code == 404
    hidden_open = client.post(
        "/api/v1/events",
        json={
            "assessmentId": assessment_id,
            "mode": "live",
            "windowStart": (datetime.now(UTC) - timedelta(minutes=5)).isoformat(),
            "windowEnd": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
        },
    )
    assert hidden_open.status_code == 404


def test_author_cannot_open_a_window(client: TestClient) -> None:
    version_id = _publish_choice(client)
    login(client, "recruiter@acme.test")
    template = client.post("/api/v1/assessments", json={"title": "Author blocked", "durationSeconds": 1800})
    added = client.post(
        f"/api/v1/assessments/{template.json()['id']}/items",
        json={"challengeVersionId": version_id, "weight": 1},
    )
    assert added.status_code == 200, added.text
    login(client, "author@acme.test")
    now = datetime.now(UTC)
    denied = client.post(
        "/api/v1/events",
        json={
            "assessmentId": template.json()["id"],
            "mode": "live",
            "windowStart": (now - timedelta(minutes=5)).isoformat(),
            "windowEnd": (now + timedelta(hours=1)).isoformat(),
        },
    )
    assert denied.status_code == 403

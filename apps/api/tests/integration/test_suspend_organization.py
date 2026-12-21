from datetime import UTC, datetime, timedelta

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


def _org_id(slug: str = "acme") -> str:
    with get_migration_engine().begin() as connection:
        return str(connection.execute(text("SELECT id FROM organizations WHERE slug = :slug"), {"slug": slug}).scalar_one())


def _publish_event(client: TestClient) -> str:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": "suspend-choice",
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
        json={"challengeVersionId": version_id, "title": "Suspend screen", "durationSeconds": 1800, **_window()},
    )
    assert event.status_code == 200, event.text
    return event.json()["eventId"]


def test_suspended_organization_rejects_sessions_and_attempts(client: TestClient) -> None:
    event_id = _publish_event(client)
    invited = client.post("/api/v1/invitations", json={"eventId": event_id, "email": "suspend.candidate@example.test"})
    pending = client.post("/api/v1/invitations", json={"eventId": event_id, "email": "pending.candidate@example.test"})
    assert invited.status_code == 200, invited.text
    assert pending.status_code == 200, pending.text
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    assert redeemed.status_code == 200, redeemed.text
    assignment_id = redeemed.json()["assignmentId"]
    candidate_session = redeemed.cookies["sf_session"]
    candidate_csrf = redeemed.cookies["sf_csrf"]

    login(client, "admin@acme.test")
    suspended = client.post(f"/api/v1/organizations/{_org_id()}:suspend")
    assert suspended.status_code == 200, suspended.text
    assert suspended.json()["status"] == "suspended"

    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    denied_login = client.post("/api/v1/auth/dev-login", json={"email": "recruiter@acme.test"})
    assert denied_login.status_code == 403

    blocked_redeem = client.post("/api/v1/invitations:redeem", json={"token": pending.json()["token"]})
    assert blocked_redeem.status_code == 404

    client.cookies.set("sf_session", candidate_session)
    client.headers["x-csrf-token"] = candidate_csrf
    blocked_attempt = client.post("/api/v1/attempts", json={"assignmentId": assignment_id})
    assert blocked_attempt.status_code in {401, 403}

    login(client, "admin@acme.test")
    # Filter by action: a platform administrator's listing also holds the platform trail, which other tests share.
    listed = client.get("/api/v1/audit-events", params={"organizationId": _org_id(), "action": "organization.suspended"})
    assert listed.status_code == 200, listed.text
    assert any(row["action"] == "organization.suspended" for row in listed.json()["data"])
    assert "correctOptionIds" not in listed.text


def test_recruiter_cannot_suspend_an_organization(client: TestClient) -> None:
    login(client, "recruiter@acme.test")
    refused = client.post(f"/api/v1/organizations/{_org_id()}:suspend")
    assert refused.status_code == 403

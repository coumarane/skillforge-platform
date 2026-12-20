"""Template completion counts include submitted, expired and cancelled attempts."""

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import drain_evaluations, join_organization, login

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
            "slug": f"count-{uuid4().hex[:8]}",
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


def _template_event(client: TestClient) -> tuple[str, str]:
    version_id = _publish_choice(client)
    login(client, "recruiter@acme.test")
    template = client.post(
        "/api/v1/assessments",
        json={"title": "Completion", "durationSeconds": 1800, "randomizeOrder": False},
    )
    assessment_id = template.json()["id"]
    added = client.post(
        f"/api/v1/assessments/{assessment_id}/items",
        json={"challengeVersionId": version_id, "weight": 1},
    )
    assert added.status_code == 200, added.text
    event = client.post("/api/v1/events", json={"assessmentId": assessment_id, "title": "Completion", **_window()})
    assert event.status_code == 200, event.text
    return assessment_id, event.json()["eventId"]


def _invite_and_start(client: TestClient, event_id: str) -> dict[str, str]:
    login(client, "recruiter@acme.test")
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event_id, "email": f"count-{uuid4().hex[:8]}@example.test", "displayName": "Count"},
    )
    assert invited.status_code == 200, invited.text
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    session = redeemed.cookies["sf_session"]
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
    assert started.status_code == 200, started.text
    return {
        "attemptId": started.json()["attemptId"],
        "assignmentId": invited.json()["assignmentId"],
        "session": session,
    }


def _submit(client: TestClient, attempt_id: str) -> None:
    view = client.get(f"/api/v1/attempts/{attempt_id}").json()
    saved = client.put(
        f"/api/v1/attempts/{attempt_id}/items/{view['items'][0]['id']}/draft",
        json={"draft": {"optionId": "a"}, "draftVersion": view["items"][0]["draftVersion"]},
    )
    assert saved.status_code == 200, saved.text
    assert client.post(f"/api/v1/attempts/{attempt_id}:submit").status_code == 200
    drain_evaluations()


def test_completion_counts_include_submitted_expired_and_cancelled(client: TestClient) -> None:
    assessment_id, event_id = _template_event(client)
    submitted = _invite_and_start(client, event_id)
    _submit(client, submitted["attemptId"])

    expired = _invite_and_start(client, event_id)
    with get_migration_engine().begin() as connection:
        connection.execute(
            text("UPDATE attempts SET server_deadline_at = now() - interval '1 minute' WHERE id = :id"),
            {"id": UUID(expired["attemptId"])},
        )
    assert expire_due_attempts() == 1

    cancelled = _invite_and_start(client, event_id)
    login(client, "recruiter@acme.test")
    cancelled_event = client.post(f"/api/v1/events/{event_id}:cancel", json={"cancelInProgress": True})
    assert cancelled_event.status_code == 200, cancelled_event.text

    counts = client.get(f"/api/v1/assessments/{assessment_id}/completion")
    assert counts.status_code == 200, counts.text
    body = counts.json()
    assert body["submitted"] == 1
    assert body["expired"] == 1
    assert body["cancelled"] == 1
    assert body["inProgress"] == 0
    assert "shortlist" not in body
    assert "rank" not in body
    assert "candidates" not in body
    assert body["durationSeconds"]["count"] == 1
    assert body["scoreDistribution"] == [{"scoreTotal": 1.0, "count": 1}]

    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    client.cookies.set("sf_session", cancelled["session"])
    denied = client.get(f"/api/v1/assessments/{assessment_id}/completion")
    assert denied.status_code == 403


def test_completion_counts_hide_another_tenant(client: TestClient) -> None:
    assessment_id, _event_id = _template_event(client)
    globex = join_organization("recruiter@acme.test", "globex", "recruiter")
    login(client, "recruiter@acme.test")
    chosen = client.post("/api/v1/me/organization", json={"organizationId": globex})
    assert chosen.status_code == 200, chosen.text
    hidden = client.get(f"/api/v1/assessments/{assessment_id}/completion")
    assert hidden.status_code == 404

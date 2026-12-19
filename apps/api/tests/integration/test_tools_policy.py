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


def test_policy_text_is_frozen_in_the_attempt_snapshot(client: TestClient) -> None:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"policy-{uuid4().hex[:8]}",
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
    template = client.post(
        "/api/v1/assessments",
        json={
            "title": "Policy screen",
            "durationSeconds": 1800,
            "toolsPolicy": "No external collaboration.",
            "documentationPolicy": "Language documentation is allowed.",
        },
    )
    assert template.status_code == 200, template.text
    added = client.post(
        f"/api/v1/assessments/{template.json()['id']}/items",
        json={"challengeVersionId": version_id, "weight": 1},
    )
    assert added.status_code == 200, added.text
    event = client.post(
        "/api/v1/events",
        json={"assessmentId": template.json()["id"], "title": "Policy screen", **_window()},
    )
    assert event.status_code == 200, event.text
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event.json()["eventId"], "email": f"policy-{uuid4().hex[:8]}@example.test", "displayName": "Policy"},
    )
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
    assert started.status_code == 200, started.text
    view = client.get(f"/api/v1/attempts/{started.json()['attemptId']}")
    assert view.status_code == 200, view.text
    assert view.json()["policy"] == {
        "tools": "No external collaboration.",
        "documentation": "Language documentation is allowed.",
    }
    with get_migration_engine().begin() as connection:
        connection.execute(
            text("UPDATE assessments SET tools_policy = 'changed', documentation_policy = 'changed' WHERE id = :id"),
            {"id": UUID(template.json()["id"])},
        )
        snapshot = connection.execute(
            text("SELECT snapshot FROM attempts WHERE id = :id"),
            {"id": UUID(started.json()["attemptId"])},
        ).scalar_one()
    reloaded = client.get(f"/api/v1/attempts/{started.json()['attemptId']}")
    assert reloaded.json()["policy"]["tools"] == "No external collaboration."
    assert snapshot["toolsPolicy"] == "No external collaboration."
    assert snapshot["documentationPolicy"] == "Language documentation is allowed."

"""Publishing a report queues mail that reaches Mailpit with the organization name."""

import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import drain_evaluations, login

from skillforge.db import get_migration_engine
from skillforge.notifications.dispatch import dispatch_invitation_mail, dispatch_report_mail


def _window() -> dict[str, str]:
    now = datetime.now(UTC)
    return {
        "windowStart": (now - timedelta(minutes=5)).isoformat(),
        "windowEnd": (now + timedelta(hours=2)).isoformat(),
    }


def test_report_published_mail_reaches_mailpit_with_organization_name(client: TestClient, mailpit_api: str) -> None:
    email = f"report-mail-{uuid4().hex[:8]}@example.test"
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"mail-{uuid4().hex[:8]}",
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
        json={"challengeVersionId": version_id, "title": "Report mail", "durationSeconds": 1800, **_window()},
    )
    invited = client.post("/api/v1/invitations", json={"eventId": event.json()["eventId"], "email": email})
    assert invited.status_code == 200, invited.text
    token = invited.json()["token"]
    assert dispatch_invitation_mail() == 1
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": token})
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
    attempt_id = started.json()["attemptId"]
    view = client.get(f"/api/v1/attempts/{attempt_id}").json()
    item = view["items"][0]
    saved = client.put(
        f"/api/v1/attempts/{attempt_id}/items/{item['id']}/draft",
        json={"draft": {"optionId": "a"}, "draftVersion": item["draftVersion"]},
    )
    assert saved.status_code == 200, saved.text
    assert client.post(f"/api/v1/attempts/{attempt_id}:submit").status_code == 200
    drain_evaluations()
    login(client, "recruiter@acme.test")
    published = client.post(f"/api/v1/attempts/{attempt_id}/report:publish")
    assert published.status_code == 200, published.text
    replay = client.post(f"/api/v1/attempts/{attempt_id}/report:publish")
    assert replay.status_code == 200, replay.text
    with get_migration_engine().begin() as connection:
        pending = connection.execute(text("SELECT count(*) FROM outbox_messages WHERE event_type = 'notification.report_published'")).scalar_one()
        notes = connection.execute(text("SELECT template_key, payload FROM notifications WHERE template_key = 'report_published'")).mappings().all()
    assert pending == 1
    assert len(notes) == 1
    assert "Acme" in json.dumps(notes[0]["payload"])
    assert token not in json.dumps(notes[0]["payload"])
    assert dispatch_report_mail() == 1
    messages = httpx.get(f"{mailpit_api}/api/v1/messages", timeout=5).json()
    match = next(item for item in messages["messages"] if email in json.dumps(item) and "report published" in json.dumps(item).lower())
    latest = httpx.get(f"{mailpit_api}/api/v1/message/{match['ID']}", timeout=5).json()
    body = latest.get("Text") or latest.get("Snippet") or ""
    subject = latest.get("Subject") or ""
    assert "Acme" in body or "Acme" in subject
    assert "Report mail" in body
    assert token not in body
    assert "correctOptionIds" not in body
    assert dispatch_report_mail() == 0

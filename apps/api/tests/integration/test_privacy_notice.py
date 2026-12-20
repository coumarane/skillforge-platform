"""Privacy notice URL and staff-only purpose note for invitations."""

import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import join_organization, login

from skillforge.db import get_migration_engine
from skillforge.notifications.dispatch import dispatch_invitation_mail

VALIDATION = "urn:skillforge:problem:validation"
CONFLICT = "urn:skillforge:problem:conflict"
FORBIDDEN = "urn:skillforge:problem:forbidden"


def _organization_id(slug: str) -> str:
    with get_migration_engine().begin() as connection:
        return str(connection.execute(text("SELECT id FROM organizations WHERE slug = :slug"), {"slug": slug}).scalar_one())


def _window() -> dict[str, str]:
    now = datetime.now(UTC)
    return {"windowStart": (now - timedelta(minutes=5)).isoformat(), "windowEnd": (now + timedelta(hours=2)).isoformat()}


def test_privacy_fields_round_trip_and_stay_staff_only(client: TestClient) -> None:
    login(client, "admin@acme.test")
    organization_id = _organization_id("acme")
    patched = client.patch(
        f"/api/v1/organizations/{organization_id}",
        json={
            "version": 1,
            "privacyNoticeUrl": "https://acme.example/privacy",
            "lawfulBasisNote": "Hiring screen recorded by the controller.",
        },
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["privacyNoticeUrl"] == "https://acme.example/privacy"
    assert body["lawfulBasisNote"] == "Hiring screen recorded by the controller."
    assert body["version"] == 2
    fetched = client.get(f"/api/v1/organizations/{organization_id}")
    assert fetched.json() == body
    login(client, "recruiter@acme.test")
    staff = client.get(f"/api/v1/organizations/{organization_id}")
    assert staff.status_code == 200
    assert staff.json()["lawfulBasisNote"] == "Hiring screen recorded by the controller."
    denied = client.patch(
        f"/api/v1/organizations/{organization_id}",
        json={"version": 2, "lawfulBasisNote": "Recruiter cannot write this."},
    )
    assert denied.status_code == 403
    assert denied.json()["type"] == FORBIDDEN


def test_empty_privacy_fields_and_invalid_values(client: TestClient) -> None:
    login(client, "admin@acme.test")
    organization_id = _organization_id("acme")
    cleared = client.patch(
        f"/api/v1/organizations/{organization_id}",
        json={"version": 1, "privacyNoticeUrl": "", "lawfulBasisNote": ""},
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["privacyNoticeUrl"] == ""
    assert cleared.json()["lawfulBasisNote"] == ""
    bad_url = client.patch(
        f"/api/v1/organizations/{organization_id}",
        json={"version": 2, "privacyNoticeUrl": "javascript:alert(1)"},
    )
    assert bad_url.status_code == 422
    assert bad_url.json()["type"] == VALIDATION
    html = client.patch(
        f"/api/v1/organizations/{organization_id}",
        json={"version": 2, "lawfulBasisNote": "<b>consent</b>"},
    )
    assert html.status_code == 422
    stale = client.patch(
        f"/api/v1/organizations/{organization_id}",
        json={"version": 1, "privacyNoticeUrl": "https://acme.example/privacy"},
    )
    assert stale.status_code == 409
    assert stale.json()["type"] == CONFLICT


def test_cross_tenant_privacy_patch_is_404(client: TestClient) -> None:
    foreign = join_organization("author@acme.test", "globex", "challenge_author")
    login(client, "admin@acme.test")
    hidden = client.patch(
        f"/api/v1/organizations/{foreign}",
        json={"version": 1, "privacyNoticeUrl": "https://globex.example/privacy"},
    )
    assert hidden.status_code == 404


def test_invitation_mail_includes_retention_and_notice_and_omits_the_note(client: TestClient, mailpit_api: str) -> None:
    login(client, "admin@acme.test")
    organization_id = _organization_id("acme")
    patched = client.patch(
        f"/api/v1/organizations/{organization_id}",
        json={
            "version": 1,
            "retentionDays": 90,
            "retentionAutoDelete": True,
            "privacyNoticeUrl": "https://acme.example/privacy",
            "lawfulBasisNote": "Staff purpose note must stay off mail.",
        },
    )
    assert patched.status_code == 200, patched.text
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"privacy-{uuid4().hex[:8]}",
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
        json={"challengeVersionId": version_id, "title": "Privacy mail", "durationSeconds": 1800, **_window()},
    )
    invited = client.post("/api/v1/invitations", json={"eventId": event.json()["eventId"], "email": "privacy.candidate@example.test"})
    assert invited.status_code == 200, invited.text
    token = invited.json()["token"]
    assert dispatch_invitation_mail() == 1
    messages = httpx.get(f"{mailpit_api}/api/v1/messages", timeout=5).json()
    match = next(item for item in messages["messages"] if "privacy.candidate@example.test" in json.dumps(item))
    latest = httpx.get(f"{mailpit_api}/api/v1/message/{match['ID']}", timeout=5).json()
    body = latest.get("Text") or latest.get("Snippet") or ""
    assert "Acme" in body
    assert "Privacy mail" in body
    assert "90 days" in body
    assert "https://acme.example/privacy" in body
    assert "will be scored" in body
    assert "Staff purpose note must stay off mail." not in body
    assert "scoreTotal" not in body
    assert token in body
    with get_migration_engine().begin() as connection:
        notes = connection.execute(text("SELECT payload FROM notifications")).scalars().all()
        outbox = connection.execute(text("SELECT payload FROM outbox_messages WHERE event_type = 'notification.invitation'")).scalars().all()
        audit = connection.execute(text("SELECT metadata FROM audit_events WHERE action = 'organization.settings_updated'")).scalars().all()
    stored = json.dumps(notes) + json.dumps(outbox) + json.dumps(audit)
    assert "Staff purpose note must stay off mail." not in stored
    assert token not in stored

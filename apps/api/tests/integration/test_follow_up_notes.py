"""Follow-up notes stay off the official score and off candidate views."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import drain_evaluations, join_organization, login

from skillforge.db import get_migration_engine


def _window() -> dict[str, str]:
    now = datetime.now(UTC)
    return {
        "windowStart": (now - timedelta(minutes=5)).isoformat(),
        "windowEnd": (now + timedelta(hours=2)).isoformat(),
    }


def _publish_choice(client: TestClient, slug: str) -> str:
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": slug,
            "type": "single_choice",
            "title": "Primary key",
            "instructionsMarkdown": "Choose one.",
            "options": [{"id": "a", "markdown": "A"}, {"id": "b", "markdown": "B"}],
            "correctOptionIds": ["a"],
        },
    )
    assert created.status_code == 200, created.text
    version_id = created.json()["versionId"]
    published = client.post(f"/api/v1/challenge-versions/{version_id}:publish")
    assert published.status_code == 200, published.text
    return version_id


def _invite_and_start(client: TestClient, version_id: str, email: str) -> tuple[str, str]:
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Notes", "durationSeconds": 1800, **_window()},
    )
    assert event.status_code == 200, event.text
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event.json()["eventId"], "email": email, "displayName": "Candidate"},
    )
    assert invited.status_code == 200, invited.text
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    assert redeemed.status_code == 200, redeemed.text
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
    assert started.status_code == 200, started.text
    return started.json()["attemptId"], redeemed.cookies["sf_session"]


def _submit_choice(client: TestClient, attempt_id: str, option_id: str) -> None:
    view = client.get(f"/api/v1/attempts/{attempt_id}").json()
    item_id = view["items"][0]["id"]
    saved = client.put(
        f"/api/v1/attempts/{attempt_id}/items/{item_id}/draft",
        json={"draft": {"optionId": option_id}, "draftVersion": view["items"][0]["draftVersion"]},
    )
    assert saved.status_code == 200, saved.text
    submitted = client.post(f"/api/v1/attempts/{attempt_id}:submit")
    assert submitted.status_code == 200, submitted.text
    drain_evaluations()


def test_interviewer_note_does_not_change_the_score_and_stays_off_the_candidate_report(client: TestClient) -> None:
    login(client, "author@acme.test")
    version_id = _publish_choice(client, "follow-up-score")
    attempt_id, candidate_session = _invite_and_start(client, version_id, "notes-score@example.test")
    _submit_choice(client, attempt_id, "a")

    login(client, "interviewer@acme.test")
    before = client.get(f"/api/v1/attempts/{attempt_id}/report")
    assert before.status_code == 200, before.text
    score_before = before.json()["snapshot"]["scoreTotal"]
    added = client.post(f"/api/v1/attempts/{attempt_id}/notes", json={"body": "Ask about the failed deploy."})
    assert added.status_code == 200, added.text
    assert added.json()["body"] == "Ask about the failed deploy."
    listed = client.get(f"/api/v1/attempts/{attempt_id}/notes")
    assert listed.status_code == 200, listed.text
    assert [row["body"] for row in listed.json()["data"]] == ["Ask about the failed deploy."]
    after = client.get(f"/api/v1/attempts/{attempt_id}/report")
    assert after.json()["snapshot"]["scoreTotal"] == score_before

    published = client.post(f"/api/v1/attempts/{attempt_id}/report:publish")
    assert published.status_code == 200, published.text
    staff_report = client.get(f"/api/v1/attempts/{attempt_id}/report")
    assert staff_report.status_code == 200, staff_report.text
    assert "Ask about the failed deploy." not in staff_report.text
    assert "notes" not in staff_report.json()["snapshot"]
    csv_body = client.get(f"/api/v1/attempts/{attempt_id}/report.csv")
    assert csv_body.status_code == 200, csv_body.text
    assert "Ask about the failed deploy." not in csv_body.text

    engine = get_migration_engine()
    try:
        with engine.connect() as connection:
            rows = connection.execute(text("SELECT action, metadata FROM audit_events WHERE action = 'attempt.note_added'")).mappings().all()
    finally:
        engine.dispose()
    assert rows
    assert all("Ask about" not in str(row["metadata"]) for row in rows)
    assert all("body" not in (row["metadata"] or {}) for row in rows)

    login(client, "recruiter@acme.test")
    monitored = client.get(f"/api/v1/attempts/{attempt_id}/notes")
    assert monitored.status_code == 200, monitored.text
    assert monitored.json()["data"][0]["body"] == "Ask about the failed deploy."
    denied = client.post(f"/api/v1/attempts/{attempt_id}/notes", json={"body": "Recruiter note."})
    assert denied.status_code == 403

    login(client, "interviewer@acme.test")
    rejected = client.post(f"/api/v1/attempts/{attempt_id}/notes", json={"body": "Ask <b>later</b>."})
    assert rejected.status_code == 422
    assert [row["body"] for row in client.get(f"/api/v1/attempts/{attempt_id}/notes").json()["data"]] == ["Ask about the failed deploy."]

    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    client.cookies.set("sf_session", candidate_session)
    candidate_report = client.get(f"/api/v1/attempts/{attempt_id}/report")
    assert candidate_report.status_code == 200, candidate_report.text
    assert "Ask about the failed deploy." not in candidate_report.text
    assert client.get(f"/api/v1/attempts/{attempt_id}/notes").status_code == 403


def test_candidate_cannot_read_or_write_follow_up_notes(client: TestClient) -> None:
    login(client, "author@acme.test")
    version_id = _publish_choice(client, "follow-up-candidate")
    attempt_id, _session = _invite_and_start(client, version_id, "notes-candidate@example.test")
    _submit_choice(client, attempt_id, "b")
    hidden = client.get(f"/api/v1/attempts/{attempt_id}/notes")
    assert hidden.status_code == 403
    written = client.post(f"/api/v1/attempts/{attempt_id}/notes", json={"body": "Candidate note."})
    assert written.status_code == 403
    attempt = client.get(f"/api/v1/attempts/{attempt_id}")
    assert "Candidate note." not in attempt.text
    report = client.get(f"/api/v1/attempts/{attempt_id}/report")
    assert report.status_code == 404


def test_cross_tenant_follow_up_notes_return_404(client: TestClient) -> None:
    login(client, "author@acme.test")
    version_id = _publish_choice(client, "follow-up-tenant")
    attempt_id, _session = _invite_and_start(client, version_id, "notes-tenant@example.test")
    _submit_choice(client, attempt_id, "a")
    globex = join_organization("interviewer@acme.test", "globex", "interviewer")
    login(client, "interviewer@acme.test")
    assert client.post("/api/v1/me/organization", json={"organizationId": globex}).status_code == 200
    hidden = client.get(f"/api/v1/attempts/{attempt_id}/notes")
    assert hidden.status_code == 404
    written = client.post(f"/api/v1/attempts/{attempt_id}/notes", json={"body": "Other tenant."})
    assert written.status_code == 404

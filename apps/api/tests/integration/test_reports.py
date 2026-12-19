"""Draft reports stay staff-only. Candidates read only their published report."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import drain_evaluations, login

from skillforge.db import get_migration_engine


def _window() -> dict[str, str]:
    now = datetime.now(UTC)
    return {
        "windowStart": (now - timedelta(minutes=5)).isoformat(),
        "windowEnd": (now + timedelta(hours=2)).isoformat(),
    }


def _submitted_choice(client: TestClient, slug: str, email: str) -> tuple[str, str]:
    login(client, "author@acme.test")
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
    version_id = created.json()["versionId"]
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Report", "durationSeconds": 1800, **_window()},
    )
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event.json()["eventId"], "email": email, "displayName": "Candidate"},
    )
    token = invited.json()["token"]
    assignment_id = invited.json()["assignmentId"]
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": token})
    csrf = redeemed.cookies["sf_csrf"]
    session = redeemed.cookies["sf_session"]
    client.headers["x-csrf-token"] = csrf
    started = client.post("/api/v1/attempts", json={"assignmentId": assignment_id})
    attempt_id = started.json()["attemptId"]
    view = client.get(f"/api/v1/attempts/{attempt_id}").json()
    saved = client.put(
        f"/api/v1/attempts/{attempt_id}/items/{view['items'][0]['id']}/draft",
        json={"draft": {"optionId": "a"}, "draftVersion": view["items"][0]["draftVersion"]},
    )
    assert saved.status_code == 200, saved.text
    assert client.post(f"/api/v1/attempts/{attempt_id}:submit").status_code == 200
    drain_evaluations()
    return attempt_id, session


def test_candidate_sees_only_their_published_report(client: TestClient) -> None:
    attempt_id, candidate_session = _submitted_choice(client, "report-own", "report-own@example.test")
    other_attempt, other_session = _submitted_choice(client, "report-other", "report-other@example.test")

    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    client.cookies.set("sf_session", candidate_session)
    hidden = client.get(f"/api/v1/attempts/{attempt_id}/report")
    assert hidden.status_code == 404
    hidden_csv = client.get(f"/api/v1/attempts/{attempt_id}/report.csv")
    assert hidden_csv.status_code == 404

    login(client, "recruiter@acme.test")
    draft = client.get(f"/api/v1/attempts/{attempt_id}/report")
    assert draft.status_code == 200, draft.text
    assert draft.json()["state"] == "draft"
    assert "person is responsible" in draft.json()["snapshot"]["statement"]
    assert "correctOptionIds" not in draft.text
    published = client.post(f"/api/v1/attempts/{attempt_id}/report:publish")
    assert published.status_code == 200, published.text
    other_published = client.post(f"/api/v1/attempts/{other_attempt}/report:publish")
    assert other_published.status_code == 200, other_published.text

    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    client.cookies.set("sf_session", candidate_session)
    own = client.get(f"/api/v1/attempts/{attempt_id}/report")
    assert own.status_code == 200, own.text
    assert own.json()["state"] == "published"
    assert own.json()["snapshot"]["scoreTotal"] == 1.0
    assert "person is responsible" in own.json()["snapshot"]["statement"]
    csv_body = client.get(f"/api/v1/attempts/{attempt_id}/report.csv")
    assert csv_body.status_code == 200, csv_body.text
    assert csv_body.headers["content-type"].startswith("text/csv")
    assert "scoreTotal" in csv_body.text
    assert "1.0" in csv_body.text
    assert "correctOptionIds" not in csv_body.text
    foreign = client.get(f"/api/v1/attempts/{other_attempt}/report")
    assert foreign.status_code == 404

    client.cookies.clear()
    client.cookies.set("sf_session", other_session)
    crossed = client.get(f"/api/v1/attempts/{attempt_id}/report")
    assert crossed.status_code == 404

    with get_migration_engine().begin() as connection:
        state = connection.execute(text("SELECT state FROM reports WHERE attempt_id = :id"), {"id": attempt_id}).scalar_one()
    assert state == "published"


def test_publish_stays_blocked_until_required_manual_rows_are_scored(client: TestClient) -> None:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": "report-manual",
            "type": "free_text",
            "title": "Notes",
            "instructionsMarkdown": "Write.",
            "rubricMax": "5",
        },
    )
    version_id = created.json()["versionId"]
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Manual", "durationSeconds": 1800, **_window()},
    )
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event.json()["eventId"], "email": "report-manual@example.test", "displayName": "Manual"},
    )
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
    attempt_id = started.json()["attemptId"]
    view = client.get(f"/api/v1/attempts/{attempt_id}").json()
    client.put(
        f"/api/v1/attempts/{attempt_id}/items/{view['items'][0]['id']}/draft",
        json={"draft": {"text": "Checked the logs."}, "draftVersion": view["items"][0]["draftVersion"]},
    )
    assert client.post(f"/api/v1/attempts/{attempt_id}:submit").status_code == 200
    drain_evaluations()
    login(client, "recruiter@acme.test")
    blocked = client.post(f"/api/v1/attempts/{attempt_id}/report:publish")
    assert blocked.status_code == 409
    assert blocked.json()["type"] == "urn:skillforge:problem:manual-score-missing"
    missing = client.get(f"/api/v1/attempts/{attempt_id}/report")
    assert missing.status_code == 404

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import login

from skillforge.db import get_migration_engine


def test_choice_draft_stores_confidential_fields_and_hides_them_from_candidates(client: TestClient) -> None:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": "choice-draft",
            "type": "multiple_choice",
            "title": "Keys",
            "instructionsMarkdown": "Choose all that apply.",
            "difficulty": "intermediate",
            "estimatedDurationSeconds": 900,
            "options": [{"id": "a", "markdown": "A"}, {"id": "b", "markdown": "B"}],
            "correctOptionIds": ["a", "b"],
            "skills": ["sql"],
            "tags": ["databases"],
        },
    )
    assert created.status_code == 200, created.text
    version_id = created.json()["versionId"]
    author_view = client.get(f"/api/v1/challenge-versions/{version_id}")
    assert author_view.status_code == 200, author_view.text
    body = author_view.json()
    assert body["estimatedDurationSeconds"] == 900
    assert body["skills"] == ["sql"]
    assert body["tags"] == ["databases"]
    assert body["configuration"]["correctOptionIds"] == ["a", "b"]
    assert "correctOptionIds" not in body["publicConfig"]
    html = client.post(
        "/api/v1/challenges",
        json={
            "slug": "html-draft",
            "type": "true_false",
            "title": "Nulls",
            "instructionsMarkdown": "Answer <script>alert(1)</script>",
            "correctOptionIds": ["true"],
        },
    )
    assert html.status_code == 422
    login(client, "recruiter@acme.test")
    public = client.get(f"/api/v1/challenge-versions/{version_id}")
    assert public.status_code == 200, public.text
    assert "configuration" not in public.json()
    assert "correctOptionIds" not in public.text
    login(client, "author@acme.test")
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    login(client, "recruiter@acme.test")
    now = datetime.now(UTC)
    event = client.post(
        "/api/v1/events",
        json={
            "challengeVersionId": version_id,
            "title": "Screen",
            "durationSeconds": 1800,
            "windowStart": (now - timedelta(minutes=5)).isoformat(),
            "windowEnd": (now + timedelta(hours=2)).isoformat(),
        },
    )
    invited = client.post("/api/v1/invitations", json={"eventId": event.json()["eventId"], "email": "draft@example.test"})
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
    view = client.get(f"/api/v1/attempts/{started.json()['attemptId']}")
    assert view.status_code == 200, view.text
    assert "correctOptionIds" not in view.text
    with get_migration_engine().begin() as connection:
        stored = connection.execute(
            text("SELECT estimated_duration_seconds FROM challenge_versions WHERE id = :id"),
            {"id": version_id},
        ).scalar_one()
    assert stored == 900

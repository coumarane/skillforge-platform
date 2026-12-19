from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import join_organization, login

from skillforge.db import get_engine, get_migration_engine


def _window() -> dict[str, str]:
    now = datetime.now(UTC)
    return {
        "windowStart": (now - timedelta(minutes=5)).isoformat(),
        "windowEnd": (now + timedelta(hours=2)).isoformat(),
    }


def _draft(client: TestClient, slug: str) -> dict:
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
    return created.json()


def test_review_publish_archive_and_new_draft_keep_published_content_frozen(client: TestClient) -> None:
    login(client, "author@acme.test")
    drafted = _draft(client, f"review-{uuid4().hex[:8]}")
    version_id = drafted["versionId"]
    challenge_id = drafted["challengeId"]
    reviewed = client.post(f"/api/v1/challenge-versions/{version_id}:submit-review")
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["state"] == "in_review"
    published = client.post(f"/api/v1/challenge-versions/{version_id}:publish")
    assert published.status_code == 200, published.text
    me = client.get("/api/v1/me").json()
    for statement in (
        "UPDATE challenge_versions SET instructions_markdown = 'changed' WHERE id = :id",
        "UPDATE challenge_versions SET configuration = '{\"options\":[]}'::jsonb WHERE id = :id",
        "UPDATE evaluation_criteria SET weight = 9 WHERE challenge_version_id = :id",
    ):
        with get_engine().begin() as connection:
            connection.execute(text("SELECT set_config('app.current_organization_id', :org, true)"), {"org": me["organizationId"]})
            connection.execute(text("SELECT set_config('app.candidate_scope', 'off', true)"))
            with pytest.raises(Exception, match="immutable"):
                connection.execute(text(statement), {"id": UUID(version_id)})
    published_view = client.get(f"/api/v1/challenge-versions/{version_id}").json()
    archived = client.post(f"/api/v1/challenge-versions/{version_id}:archive")
    assert archived.status_code == 200, archived.text
    view = client.get(f"/api/v1/challenge-versions/{version_id}")
    assert view.json()["state"] == "archived"
    assert view.json()["instructionsMarkdown"] == "Choose one."
    assert view.json()["configuration"] == published_view["configuration"]
    assert view.json()["criteria"] == published_view["criteria"]
    nxt = client.post(f"/api/v1/challenges/{challenge_id}/versions")
    assert nxt.status_code == 200, nxt.text
    assert nxt.json()["state"] == "draft"
    assert nxt.json()["versionId"] != version_id
    source = client.get(f"/api/v1/challenge-versions/{version_id}")
    assert source.json()["instructionsMarkdown"] == "Choose one."


def test_attempt_keeps_the_original_version_after_a_newer_publish(client: TestClient) -> None:
    login(client, "author@acme.test")
    drafted = _draft(client, f"snap-{uuid4().hex[:8]}")
    version_id = drafted["versionId"]
    challenge_id = drafted["challengeId"]
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Screen", "durationSeconds": 1800, **_window()},
    )
    invited = client.post("/api/v1/invitations", json={"eventId": event.json()["eventId"], "email": "snap@example.test"})
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
    attempt_id = started.json()["attemptId"]
    login(client, "author@acme.test")
    nxt = client.post(f"/api/v1/challenges/{challenge_id}/versions")
    assert nxt.status_code == 200, nxt.text
    assert client.post(f"/api/v1/challenge-versions/{nxt.json()['versionId']}:publish").status_code == 200
    with get_migration_engine().begin() as connection:
        snapshot = connection.execute(text("SELECT snapshot FROM attempts WHERE id = :id"), {"id": attempt_id}).scalar_one()
    assert snapshot["items"][0]["challengeVersionId"] == version_id


def test_a_second_organization_cannot_review_or_archive_the_version(client: TestClient) -> None:
    login(client, "author@acme.test")
    drafted = _draft(client, f"foreign-{uuid4().hex[:8]}")
    version_id = drafted["versionId"]
    challenge_id = drafted["challengeId"]
    globex = join_organization("author@acme.test", "globex", "challenge_author")
    login(client, "author@acme.test")
    assert client.post("/api/v1/me/organization", json={"organizationId": globex}).status_code == 200
    assert client.post(f"/api/v1/challenge-versions/{version_id}:submit-review").status_code == 404
    assert client.post(f"/api/v1/challenge-versions/{version_id}:archive").status_code == 404
    assert client.post(f"/api/v1/challenges/{challenge_id}/versions").status_code == 404

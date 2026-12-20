"""Duplicating a published challenge creates a new draft and leaves the source unchanged."""

from datetime import UTC, datetime, timedelta
from io import BytesIO
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import join_organization, login

from skillforge.db import get_migration_engine


def _window() -> dict[str, str]:
    now = datetime.now(UTC)
    return {
        "windowStart": (now - timedelta(minutes=5)).isoformat(),
        "windowEnd": (now + timedelta(hours=2)).isoformat(),
    }


def test_duplicate_copies_confidential_assets_into_a_new_draft(client: TestClient) -> None:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"dup-{uuid4().hex[:8]}",
            "type": "single_choice",
            "title": "Primary key",
            "instructionsMarkdown": "Choose one.",
            "options": [{"id": "a", "markdown": "A"}, {"id": "b", "markdown": "B"}],
            "correctOptionIds": ["a"],
        },
    )
    assert created.status_code == 200, created.text
    challenge_id = created.json()["challengeId"]
    version_id = created.json()["versionId"]
    confidential = client.post(
        f"/api/v1/challenge-versions/{version_id}/assets",
        data={"kind": "solution"},
        files={"file": ("solution.txt", BytesIO(b"hidden solution"), "text/plain")},
    )
    assert confidential.status_code == 200, confidential.text
    assert confidential.json()["visibility"] == "confidential"
    published = client.post(f"/api/v1/challenge-versions/{version_id}:publish")
    assert published.status_code == 200, published.text
    duplicated = client.post(f"/api/v1/challenges/{challenge_id}:duplicate")
    assert duplicated.status_code == 200, duplicated.text
    copy = duplicated.json()
    assert copy["challengeId"] != challenge_id
    assert copy["state"] == "draft"
    source = client.get(f"/api/v1/challenge-versions/{version_id}")
    assert source.status_code == 200, source.text
    assert source.json()["state"] == "published"
    assert source.json()["title"] == "Primary key"
    draft = client.get(f"/api/v1/challenge-versions/{copy['versionId']}")
    assert draft.status_code == 200, draft.text
    assert draft.json()["state"] == "draft"
    assert draft.json()["configuration"]["correctOptionIds"] == ["a"]
    with get_migration_engine().begin() as connection:
        source_org = connection.execute(
            text("SELECT organization_id FROM challenges WHERE id = :id"),
            {"id": challenge_id},
        ).scalar_one()
        copy_org = connection.execute(
            text("SELECT organization_id FROM challenges WHERE id = :id"),
            {"id": copy["challengeId"]},
        ).scalar_one()
        copied = (
            connection.execute(
                text(
                    """
                SELECT id, visibility, kind FROM challenge_assets
                WHERE challenge_version_id = :id
                """
                ),
                {"id": copy["versionId"]},
            )
            .mappings()
            .all()
        )
        source_assets = connection.execute(
            text("SELECT count(*) FROM challenge_assets WHERE challenge_version_id = :id"),
            {"id": version_id},
        ).scalar_one()
    assert copy_org == source_org
    assert source_assets == 1
    assert len(copied) == 1
    assert copied[0]["visibility"] == "confidential"
    assert copied[0]["kind"] == "solution"
    assert str(copied[0]["id"]) != confidential.json()["id"]
    downloaded = client.get(f"/api/v1/assets/{copied[0]['id']}")
    assert downloaded.status_code == 200
    assert downloaded.content == b"hidden solution"

    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Screen", "durationSeconds": 1800, **_window()},
    )
    assert event.status_code == 200, event.text
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event.json()["eventId"], "email": "dup-candidate@example.test"},
    )
    assert invited.status_code == 200, invited.text
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    assert redeemed.status_code == 200, redeemed.text
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    hidden = client.get(f"/api/v1/assets/{copied[0]['id']}")
    assert hidden.status_code == 404
    assert client.post(f"/api/v1/challenges/{challenge_id}:duplicate").status_code in {401, 403}


def test_a_second_organization_cannot_duplicate_the_challenge(client: TestClient) -> None:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"dup-foreign-{uuid4().hex[:8]}",
            "type": "single_choice",
            "title": "Primary key",
            "instructionsMarkdown": "Choose one.",
            "options": [{"id": "a", "markdown": "A"}, {"id": "b", "markdown": "B"}],
            "correctOptionIds": ["a"],
        },
    )
    assert created.status_code == 200, created.text
    challenge_id = created.json()["challengeId"]
    version_id = created.json()["versionId"]
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    globex = join_organization("author@acme.test", "globex", "challenge_author")
    login(client, "author@acme.test")
    assert client.post("/api/v1/me/organization", json={"organizationId": globex}).status_code == 200
    assert client.post(f"/api/v1/challenges/{challenge_id}:duplicate").status_code == 404

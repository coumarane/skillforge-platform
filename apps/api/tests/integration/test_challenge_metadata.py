from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import join_organization, login

from skillforge.db import get_migration_engine


def test_draft_stores_category_difficulty_duration_and_max_score(client: TestClient) -> None:
    login(client, "author@acme.test")
    category = client.post("/api/v1/challenge-categories", json={"name": f"Databases {uuid4().hex[:6]}"})
    assert category.status_code == 200, category.text
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"meta-{uuid4().hex[:8]}",
            "type": "single_choice",
            "title": "Primary key",
            "instructionsMarkdown": "Choose one.",
            "difficulty": "advanced",
            "estimatedDurationSeconds": 1200,
            "categoryId": category.json()["id"],
            "options": [{"id": "a", "markdown": "A"}, {"id": "b", "markdown": "B"}],
            "correctOptionIds": ["a"],
            "skills": ["sql"],
            "tags": ["databases"],
        },
    )
    assert created.status_code == 200, created.text
    view = client.get(f"/api/v1/challenge-versions/{created.json()['versionId']}")
    assert view.status_code == 200, view.text
    body = view.json()
    assert body["difficulty"] == "advanced"
    assert body["estimatedDurationSeconds"] == 1200
    assert body["maxScore"] == 1.0
    assert body["categoryId"] == category.json()["id"]
    assert body["skills"] == ["sql"]
    assert body["tags"] == ["databases"]
    invalid = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"bad-{uuid4().hex[:8]}",
            "type": "single_choice",
            "title": "Bad",
            "difficulty": "legendary",
            "options": [{"id": "a", "markdown": "A"}],
            "correctOptionIds": ["a"],
        },
    )
    assert invalid.status_code == 422, invalid.text


def test_a_second_organization_cannot_use_the_category(client: TestClient) -> None:
    login(client, "author@acme.test")
    category = client.post("/api/v1/challenge-categories", json={"name": f"Hidden {uuid4().hex[:6]}"})
    category_id = category.json()["id"]
    join_organization("author@acme.test", "globex", "organization_administrator")
    login(client, "author@acme.test")
    with get_migration_engine().begin() as connection:
        globex = str(connection.execute(text("SELECT id FROM organizations WHERE slug = 'globex'")).scalar_one())
    assert client.post("/api/v1/me/organization", json={"organizationId": globex}).status_code == 200
    listed = client.get("/api/v1/challenge-categories")
    assert listed.status_code == 200
    assert all(item["id"] != category_id for item in listed.json()["data"])
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"foreign-{uuid4().hex[:8]}",
            "type": "single_choice",
            "title": "Foreign",
            "categoryId": category_id,
            "options": [{"id": "a", "markdown": "A"}],
            "correctOptionIds": ["a"],
        },
    )
    assert created.status_code == 404, created.text

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import join_organization, login

from skillforge.db import get_migration_engine


def _publish_choice(client: TestClient, slug: str) -> str:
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
    return version_id


def test_template_accepts_published_versions_and_stores_weights(client: TestClient) -> None:
    version_id = _publish_choice(client, f"tpl-{uuid4().hex[:8]}")
    login(client, "author@acme.test")
    draft = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"draft-{uuid4().hex[:8]}",
            "type": "single_choice",
            "title": "Draft only",
            "instructionsMarkdown": "Choose one.",
            "options": [{"id": "a", "markdown": "A"}, {"id": "b", "markdown": "B"}],
            "correctOptionIds": ["a"],
        },
    )
    login(client, "recruiter@acme.test")
    created = client.post(
        "/api/v1/assessments",
        json={"title": "Backend screen", "durationSeconds": 1800, "randomizeOrder": True},
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["status"] == "draft"
    assert body["randomizeOrder"] is True
    assert body["passingThresholdPercent"] is None
    unpublished = client.post(
        f"/api/v1/assessments/{body['id']}/items",
        json={"challengeVersionId": draft.json()["versionId"], "weight": 1},
    )
    assert unpublished.status_code == 422
    zero = client.post(
        f"/api/v1/assessments/{body['id']}/items",
        json={"challengeVersionId": version_id, "weight": 0},
    )
    assert zero.status_code == 422
    added = client.post(
        f"/api/v1/assessments/{body['id']}/items",
        json={"challengeVersionId": version_id, "weight": 2.5},
    )
    assert added.status_code == 200, added.text
    assert added.json()["items"][0]["weight"] == "2.50"
    patched = client.patch(
        f"/api/v1/assessments/{body['id']}",
        json={"version": added.json()["version"], "passingThresholdPercent": 70},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["passingThresholdPercent"] == "70.00"
    listed = client.get("/api/v1/assessments")
    assert listed.status_code == 200
    assert any(row["id"] == body["id"] for row in listed.json()["data"])
    with get_migration_engine().begin() as connection:
        connection.execute(text("UPDATE assessments SET status = 'published' WHERE id = :id"), {"id": body["id"]})
    with get_migration_engine().begin() as connection:
        with pytest.raises(Exception, match="immutable"):
            connection.execute(text("DELETE FROM assessment_items WHERE assessment_id = :id"), {"id": body["id"]})


def test_another_organization_cannot_read_a_template(client: TestClient) -> None:
    login(client, "recruiter@acme.test")
    created = client.post("/api/v1/assessments", json={"title": "Hidden template"})
    assessment_id = created.json()["id"]
    join_organization("recruiter@acme.test", "globex", "recruiter")
    login(client, "recruiter@acme.test")
    globex = client.post("/api/v1/me/organization", json={"organizationId": _globex_id()})
    assert globex.status_code == 200
    hidden = client.get(f"/api/v1/assessments/{assessment_id}")
    assert hidden.status_code == 404


def _globex_id() -> str:
    with get_migration_engine().begin() as connection:
        return str(connection.execute(text("SELECT id FROM organizations WHERE slug = 'globex'")).scalar_one())

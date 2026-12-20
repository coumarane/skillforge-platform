from datetime import UTC, datetime, timedelta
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
    assert added.json()["items"][0]["mandatory"] is True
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
    patched = client.patch(f"/api/v1/assessments/{assessment_id}", json={"version": 1, "title": "Stolen"})
    assert patched.status_code == 404
    hidden_item = client.post(
        f"/api/v1/assessments/{assessment_id}/items",
        json={"challengeVersionId": str(uuid4()), "weight": 1, "mandatory": False},
    )
    assert hidden_item.status_code == 404


def test_draft_template_patch_rejects_stale_published_and_unauthorized(client: TestClient) -> None:
    version_id = _publish_choice(client, f"patch-{uuid4().hex[:8]}")
    login(client, "recruiter@acme.test")
    created = client.post("/api/v1/assessments", json={"title": "Editable draft", "durationSeconds": 1800})
    assert created.status_code == 200, created.text
    assessment_id = created.json()["id"]
    version = created.json()["version"]
    saved = client.patch(
        f"/api/v1/assessments/{assessment_id}",
        json={
            "version": version,
            "title": "Edited draft",
            "durationSeconds": 2400,
            "passingThresholdPercent": 70,
            "randomizeOrder": True,
            "toolsPolicy": "No external collaboration.",
            "documentationPolicy": "Language documentation is allowed.",
        },
    )
    assert saved.status_code == 200, saved.text
    body = saved.json()
    assert body["title"] == "Edited draft"
    assert body["durationSeconds"] == 2400
    assert body["passingThresholdPercent"] == "70.00"
    assert body["randomizeOrder"] is True
    stale = client.patch(f"/api/v1/assessments/{assessment_id}", json={"version": version, "title": "Stale"})
    assert stale.status_code == 409
    login(client, "author@acme.test")
    assert client.patch(f"/api/v1/assessments/{assessment_id}", json={"version": body["version"], "title": "Author"}).status_code == 403
    login(client, "recruiter@acme.test")
    assert client.post(f"/api/v1/assessments/{assessment_id}/items", json={"challengeVersionId": version_id, "weight": 1}).status_code == 200
    now = datetime.now(UTC)
    scheduled = client.post(
        "/api/v1/events",
        json={
            "assessmentId": assessment_id,
            "durationSeconds": 2400,
            "windowStart": (now - timedelta(minutes=5)).isoformat(),
            "windowEnd": (now + timedelta(hours=2)).isoformat(),
        },
    )
    assert scheduled.status_code == 200, scheduled.text
    published = client.patch(
        f"/api/v1/assessments/{assessment_id}",
        json={"version": client.get(f"/api/v1/assessments/{assessment_id}").json()["version"], "title": "Too late"},
    )
    assert published.status_code == 409


def test_draft_item_stores_optional_flag_and_rejects_published_or_unauthorized(client: TestClient) -> None:
    version_id = _publish_choice(client, f"opt-{uuid4().hex[:8]}")
    login(client, "recruiter@acme.test")
    created = client.post("/api/v1/assessments", json={"title": "Optional item", "durationSeconds": 1800})
    assert created.status_code == 200, created.text
    assessment_id = created.json()["id"]
    added = client.post(
        f"/api/v1/assessments/{assessment_id}/items",
        json={"challengeVersionId": version_id, "weight": 1, "mandatory": False},
    )
    assert added.status_code == 200, added.text
    assert added.json()["items"][0]["mandatory"] is False
    listed = client.get(f"/api/v1/assessments/{assessment_id}")
    assert listed.status_code == 200
    assert listed.json()["items"][0]["mandatory"] is False
    login(client, "author@acme.test")
    assert (
        client.post(
            f"/api/v1/assessments/{assessment_id}/items",
            json={"challengeVersionId": version_id, "weight": 1, "mandatory": True},
        ).status_code
        == 403
    )
    login(client, "recruiter@acme.test")
    now = datetime.now(UTC)
    scheduled = client.post(
        "/api/v1/events",
        json={
            "assessmentId": assessment_id,
            "durationSeconds": 1800,
            "windowStart": (now - timedelta(minutes=5)).isoformat(),
            "windowEnd": (now + timedelta(hours=2)).isoformat(),
        },
    )
    assert scheduled.status_code == 200, scheduled.text
    published = client.post(
        f"/api/v1/assessments/{assessment_id}/items",
        json={"challengeVersionId": version_id, "weight": 1, "mandatory": True},
    )
    assert published.status_code == 409


def _globex_id() -> str:
    with get_migration_engine().begin() as connection:
        return str(connection.execute(text("SELECT id FROM organizations WHERE slug = 'globex'")).scalar_one())

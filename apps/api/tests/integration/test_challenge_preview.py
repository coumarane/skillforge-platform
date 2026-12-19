"""Author preview shows the candidate view and creates no attempt."""

from io import BytesIO
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import login

from skillforge.db import get_migration_engine


def _draft(client: TestClient) -> dict:
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"preview-{uuid4().hex[:8]}",
            "type": "single_choice",
            "title": "Primary key",
            "instructionsMarkdown": "Choose one.",
            "options": [{"id": "a", "markdown": "A"}, {"id": "b", "markdown": "B"}],
            "correctOptionIds": ["a"],
        },
    )
    assert created.status_code == 200, created.text
    return created.json()


def test_preview_renders_public_assets_and_creates_no_attempt(client: TestClient) -> None:
    login(client, "author@acme.test")
    drafted = _draft(client)
    version_id = drafted["versionId"]
    public = client.post(
        f"/api/v1/challenge-versions/{version_id}/assets",
        data={"kind": "starter"},
        files={"file": ("notes.txt", BytesIO(b"public starter"), "text/plain")},
    )
    confidential = client.post(
        f"/api/v1/challenge-versions/{version_id}/assets",
        data={"kind": "solution"},
        files={"file": ("solution.txt", BytesIO(b"hidden solution"), "text/plain")},
    )
    assert public.status_code == 200, public.text
    assert confidential.status_code == 200, confidential.text
    with get_migration_engine().begin() as connection:
        before = connection.execute(text("SELECT count(*) FROM attempts")).scalar_one()
        reports_before = connection.execute(text("SELECT count(*) FROM reports")).scalar_one()
    preview = client.get(f"/api/v1/challenge-versions/{version_id}:preview")
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["instructionsMarkdown"] == "Choose one."
    assert body["publicConfig"]["options"][0]["id"] == "a"
    assert [asset["id"] for asset in body["assets"]] == [public.json()["id"]]
    assert confidential.json()["id"] not in preview.text
    assert "correctOptionIds" not in preview.text
    assert "configuration" not in body
    with get_migration_engine().begin() as connection:
        after = connection.execute(text("SELECT count(*) FROM attempts")).scalar_one()
        reports_after = connection.execute(text("SELECT count(*) FROM reports")).scalar_one()
    assert after == before
    assert reports_after == reports_before

"""Challenge list and detail stay inside the active organization."""

from uuid import uuid4

from fastapi.testclient import TestClient
from tests.helpers import join_organization, login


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


def test_list_and_get_challenge_omit_answer_keys_for_recruiters(client: TestClient) -> None:
    login(client, "author@acme.test")
    drafted = _draft(client, f"list-{uuid4().hex[:8]}")
    listed = client.get("/api/v1/challenges")
    assert listed.status_code == 200, listed.text
    match = next(row for row in listed.json()["data"] if row["id"] == drafted["challengeId"])
    assert match["versionId"] == drafted["versionId"]
    assert match["state"] == "draft"
    assert "correctOptionIds" not in listed.text
    detail = client.get(f"/api/v1/challenges/{drafted['challengeId']}")
    assert detail.status_code == 200, detail.text
    assert detail.json()["versions"][0]["id"] == drafted["versionId"]
    assert "correctOptionIds" not in detail.text

    login(client, "recruiter@acme.test")
    recruiter_list = client.get("/api/v1/challenges")
    assert recruiter_list.status_code == 200, recruiter_list.text
    assert "correctOptionIds" not in recruiter_list.text


def test_other_organization_challenge_is_not_found(client: TestClient) -> None:
    login(client, "author@acme.test")
    drafted = _draft(client, f"iso-{uuid4().hex[:8]}")
    globex = join_organization("author@acme.test", "globex", "challenge_author")
    login(client, "author@acme.test")
    switched = client.post("/api/v1/me/organization", json={"organizationId": globex})
    assert switched.status_code == 200, switched.text
    missing = client.get(f"/api/v1/challenges/{drafted['challengeId']}")
    assert missing.status_code == 404
    listed = client.get("/api/v1/challenges")
    assert listed.status_code == 200
    assert drafted["challengeId"] not in listed.text


def test_author_can_patch_a_draft_and_published_versions_stay_frozen(client: TestClient) -> None:
    login(client, "author@acme.test")
    drafted = _draft(client, f"patch-{uuid4().hex[:8]}")
    version = client.get(f"/api/v1/challenge-versions/{drafted['versionId']}")
    assert version.status_code == 200, version.text
    patched = client.patch(
        f"/api/v1/challenge-versions/{drafted['versionId']}",
        json={
            "version": version.json()["version"],
            "title": "Updated primary key",
            "correctOptionIds": ["b"],
        },
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["title"] == "Updated primary key"
    assert patched.json()["configuration"]["correctOptionIds"] == ["b"]
    assert patched.json()["version"] == version.json()["version"] + 1
    stale = client.patch(
        f"/api/v1/challenge-versions/{drafted['versionId']}",
        json={"version": version.json()["version"], "title": "Stale"},
    )
    assert stale.status_code == 409
    preview = client.get(f"/api/v1/challenge-versions/{drafted['versionId']}:preview")
    assert preview.status_code == 200, preview.text
    assert "correctOptionIds" not in preview.text
    assert client.post(f"/api/v1/challenge-versions/{drafted['versionId']}:publish").status_code == 200
    frozen = client.patch(
        f"/api/v1/challenge-versions/{drafted['versionId']}",
        json={"version": patched.json()["version"], "title": "After publish"},
    )
    assert frozen.status_code == 409

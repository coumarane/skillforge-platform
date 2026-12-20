from datetime import UTC, datetime, timedelta
from io import BytesIO
from uuid import uuid4

from fastapi.testclient import TestClient
from tests.helpers import join_organization, login

from skillforge.challenges.storage import list_keys
from skillforge.config import get_settings


def _window() -> dict[str, str]:
    now = datetime.now(UTC)
    return {
        "windowStart": (now - timedelta(minutes=5)).isoformat(),
        "windowEnd": (now + timedelta(hours=2)).isoformat(),
    }


def _draft(client: TestClient) -> dict:
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"asset-{uuid4().hex[:8]}",
            "type": "single_choice",
            "title": "Primary key",
            "instructionsMarkdown": "Choose one.",
            "options": [{"id": "a", "markdown": "A"}, {"id": "b", "markdown": "B"}],
            "correctOptionIds": ["a"],
        },
    )
    assert created.status_code == 200, created.text
    return created.json()


def _upload(client: TestClient, version_id: str, kind: str, body: bytes = b"starter notes") -> dict:
    response = client.post(
        f"/api/v1/challenge-versions/{version_id}/assets",
        data={"kind": kind},
        files={"file": ("notes.txt", BytesIO(body), "text/plain")},
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert "objectKey" not in payload
    assert "bucket" not in payload
    return payload


def test_confidential_upload_uses_the_confidential_bucket_and_hides_keys(client: TestClient) -> None:
    login(client, "author@acme.test")
    drafted = _draft(client)
    version_id = drafted["versionId"]
    public = _upload(client, version_id, "starter", b"public starter")
    confidential = _upload(client, version_id, "solution", b"hidden solution")
    settings = get_settings()
    public_keys = list_keys(bucket=settings.s3_assets_bucket, prefix="org/")
    confidential_keys = list_keys(bucket=settings.s3_confidential_bucket, prefix="org/")
    assert any(public["id"] in key and "/public/" in key for key in public_keys)
    assert any(confidential["id"] in key and "/confidential/" in key for key in confidential_keys)
    assert all(confidential["id"] not in key for key in public_keys)
    downloaded = client.get(f"/api/v1/assets/{confidential['id']}")
    assert downloaded.status_code == 200
    assert downloaded.content == b"hidden solution"
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Screen", "durationSeconds": 1800, **_window()},
    )
    invited = client.post("/api/v1/invitations", json={"eventId": event.json()["eventId"], "email": "asset@example.test"})
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
    view = client.get(f"/api/v1/attempts/{started.json()['attemptId']}")
    encoded = view.text
    item_assets = view.json()["items"][0]["assets"]
    assert public["id"] in {item["id"] for item in item_assets}
    assert all(item["visibility"] == "public" for item in item_assets)
    assert confidential["id"] not in encoded
    assert "objectKey" not in encoded
    assert "skillforge-confidential" not in encoded
    hidden = client.get(f"/api/v1/assets/{confidential['id']}")
    assert hidden.status_code == 404
    visible = client.get(f"/api/v1/assets/{public['id']}")
    assert visible.status_code == 200
    assert visible.content == b"public starter"


def test_candidate_cannot_download_a_public_asset_from_another_attempt(client: TestClient) -> None:
    login(client, "author@acme.test")
    first = _draft(client)
    second = _draft(client)
    first_public = _upload(client, first["versionId"], "starter", b"first starter")
    second_public = _upload(client, second["versionId"], "resource", b"second resource")
    assert client.post(f"/api/v1/challenge-versions/{first['versionId']}:publish").status_code == 200
    assert client.post(f"/api/v1/challenge-versions/{second['versionId']}:publish").status_code == 200
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": first["versionId"], "title": "Screen", "durationSeconds": 1800, **_window()},
    )
    invited = client.post("/api/v1/invitations", json={"eventId": event.json()["eventId"], "email": "scope@example.test"})
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
    assert started.status_code == 200, started.text
    assert client.get(f"/api/v1/assets/{first_public['id']}").status_code == 200
    hidden = client.get(f"/api/v1/assets/{second_public['id']}")
    assert hidden.status_code == 404


def test_a_second_organization_cannot_download_the_asset(client: TestClient) -> None:
    login(client, "author@acme.test")
    drafted = _draft(client)
    uploaded = _upload(client, drafted["versionId"], "resource")
    globex = join_organization("author@acme.test", "globex", "challenge_author")
    login(client, "author@acme.test")
    assert client.post("/api/v1/me/organization", json={"organizationId": globex}).status_code == 200
    hidden = client.get(f"/api/v1/assets/{uploaded['id']}")
    assert hidden.status_code == 404


def test_version_lists_confidential_assets_only_for_authors(client: TestClient) -> None:
    login(client, "author@acme.test")
    drafted = _draft(client)
    version_id = drafted["versionId"]
    public = _upload(client, version_id, "starter", b"public starter")
    confidential = _upload(client, version_id, "solution", b"hidden solution")
    author_view = client.get(f"/api/v1/challenge-versions/{version_id}").json()
    author_ids = {item["id"] for item in author_view["assets"]}
    assert public["id"] in author_ids
    assert confidential["id"] in author_ids
    assert all("objectKey" not in item and "bucket" not in item for item in author_view["assets"])
    preview = client.get(f"/api/v1/challenge-versions/{version_id}:preview").json()
    preview_ids = {item["id"] for item in preview["assets"]}
    assert public["id"] in preview_ids
    assert confidential["id"] not in preview_ids
    login(client, "recruiter@acme.test")
    recruiter_view = client.get(f"/api/v1/challenge-versions/{version_id}").json()
    recruiter_ids = {item["id"] for item in recruiter_view["assets"]}
    assert public["id"] in recruiter_ids
    assert confidential["id"] not in recruiter_ids

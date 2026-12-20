from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import join_organization, login

from skillforge.db import get_migration_engine


def test_recruiter_creates_reads_and_updates_a_profile(client: TestClient) -> None:
    login(client, "recruiter@acme.test")
    position = client.post("/api/v1/positions", json={"title": "Backend engineer", "description": "Platform"})
    assert position.status_code == 200, position.text
    created = client.post(
        "/api/v1/candidates",
        json={"email": "Ada.Lovelace@Example.Test", "displayName": "Ada Lovelace", "jobPositionId": position.json()["id"]},
    )
    assert created.status_code == 200, created.text
    body = created.json()
    assert body["email"] == "ada.lovelace@example.test"
    assert body["status"] == "invited"
    assert body["jobPositionId"] == position.json()["id"]
    listed = client.get("/api/v1/candidates")
    assert listed.status_code == 200
    assert any(item["id"] == body["id"] for item in listed.json()["data"])
    patched = client.patch(f"/api/v1/candidates/{body['id']}", json={"displayName": "Ada"})
    assert patched.status_code == 200, patched.text
    assert patched.json()["displayName"] == "Ada"
    fetched = client.get(f"/api/v1/candidates/{body['id']}")
    assert fetched.json()["displayName"] == "Ada"


def test_duplicate_email_in_the_same_organization_is_409(client: TestClient) -> None:
    login(client, "recruiter@acme.test")
    payload = {"email": "dup@example.test", "displayName": "Dup"}
    assert client.post("/api/v1/candidates", json=payload).status_code == 200
    again = client.post("/api/v1/candidates", json=payload)
    assert again.status_code == 409, again.text


def test_a_second_organization_cannot_read_the_profile(client: TestClient) -> None:
    login(client, "recruiter@acme.test")
    created = client.post("/api/v1/candidates", json={"email": "hidden@example.test", "displayName": "Hidden"})
    candidate_id = created.json()["id"]
    join_organization("author@acme.test", "globex", "organization_administrator")
    login(client, "author@acme.test")
    assert client.post("/api/v1/me/organization", json={"organizationId": _globex_id()}).status_code == 200
    hidden = client.get(f"/api/v1/candidates/{candidate_id}")
    assert hidden.status_code == 404, hidden.text
    listed = client.get("/api/v1/candidates")
    assert listed.status_code == 200
    assert all(item["id"] != candidate_id for item in listed.json()["data"])


def test_an_invitation_attaches_to_an_existing_profile(client: TestClient) -> None:
    login(client, "author@acme.test")
    challenge = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"profile-{uuid4().hex[:8]}",
            "type": "single_choice",
            "title": "Primary key",
            "options": [{"id": "a", "markdown": "A"}, {"id": "b", "markdown": "B"}],
            "correctOptionIds": ["a"],
        },
    )
    version_id = challenge.json()["versionId"]
    client.post(f"/api/v1/challenge-versions/{version_id}:publish")
    login(client, "recruiter@acme.test")
    profile = client.post("/api/v1/candidates", json={"email": "precreated@example.test", "displayName": "Pre"})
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
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event.json()["eventId"], "email": "precreated@example.test", "displayName": "Pre"},
    )
    assert invited.status_code == 200, invited.text
    listed = client.get("/api/v1/candidates")
    matches = [item for item in listed.json()["data"] if item["email"] == "precreated@example.test"]
    assert len(matches) == 1
    assert matches[0]["id"] == profile.json()["id"]


def test_a_candidate_session_cannot_list_or_create_candidates(client: TestClient) -> None:
    login(client, "author@acme.test")
    challenge = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"cand-{uuid4().hex[:8]}",
            "type": "single_choice",
            "title": "Primary key",
            "options": [{"id": "a", "markdown": "A"}, {"id": "b", "markdown": "B"}],
            "correctOptionIds": ["a"],
        },
    )
    version_id = challenge.json()["versionId"]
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
    invited = client.post("/api/v1/invitations", json={"eventId": event.json()["eventId"], "email": "scope-candidate@example.test"})
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    assert redeemed.status_code == 200, redeemed.text
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    assert client.get("/api/v1/candidates").status_code == 403
    assert client.post("/api/v1/candidates", json={"email": "other@example.test", "displayName": "Other"}).status_code == 403


def _globex_id() -> str:
    with get_migration_engine().begin() as connection:
        return str(connection.execute(text("SELECT id FROM organizations WHERE slug = 'globex'")).scalar_one())

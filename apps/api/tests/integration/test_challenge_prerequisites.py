"""Authors record prerequisites. Template assembly warns when one is missing."""

from uuid import uuid4

from fastapi.testclient import TestClient
from tests.helpers import join_organization, login


def _draft(client: TestClient, slug: str, title: str) -> dict:
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": slug,
            "type": "single_choice",
            "title": title,
            "instructionsMarkdown": "Choose one.",
            "options": [{"id": "a", "markdown": "A"}, {"id": "b", "markdown": "B"}],
            "correctOptionIds": ["a"],
        },
    )
    assert created.status_code == 200, created.text
    return created.json()


def _publish(client: TestClient, slug: str, title: str) -> dict:
    drafted = _draft(client, slug, title)
    published = client.post(f"/api/v1/challenge-versions/{drafted['versionId']}:publish")
    assert published.status_code == 200, published.text
    return drafted


def test_prerequisites_are_stored_returned_and_warn_during_assembly(client: TestClient) -> None:
    login(client, "author@acme.test")
    foundation = _publish(client, f"pre-{uuid4().hex[:8]}", "Foundations")
    advanced = _draft(client, f"adv-{uuid4().hex[:8]}", "Advanced")
    stored = client.put(
        f"/api/v1/challenge-versions/{advanced['versionId']}/prerequisites",
        json={"prerequisiteVersionIds": [foundation["versionId"]]},
    )
    assert stored.status_code == 200, stored.text
    assert stored.json()["prerequisites"] == [foundation["versionId"]]
    fetched = client.get(f"/api/v1/challenge-versions/{advanced['versionId']}")
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["prerequisites"] == [foundation["versionId"]]
    assert client.post(f"/api/v1/challenge-versions/{advanced['versionId']}:publish").status_code == 200
    frozen = client.put(
        f"/api/v1/challenge-versions/{advanced['versionId']}/prerequisites",
        json={"prerequisiteVersionIds": []},
    )
    assert frozen.status_code == 409

    login(client, "recruiter@acme.test")
    created = client.post("/api/v1/assessments", json={"title": "Screen", "durationSeconds": 1800})
    assert created.status_code == 200, created.text
    warned = client.post(
        f"/api/v1/assessments/{created.json()['id']}/items",
        json={"challengeVersionId": advanced["versionId"], "weight": 1},
    )
    assert warned.status_code == 200, warned.text
    assert warned.json()["warnings"] == [
        {
            "code": "missing_prerequisite",
            "challengeVersionId": advanced["versionId"],
            "prerequisiteVersionId": foundation["versionId"],
        }
    ]
    completed = client.post(
        f"/api/v1/assessments/{created.json()['id']}/items",
        json={"challengeVersionId": foundation["versionId"], "weight": 1},
    )
    assert completed.status_code == 200, completed.text
    assert completed.json()["warnings"] == []
    listed = client.get(f"/api/v1/assessments/{created.json()['id']}")
    assert listed.status_code == 200, listed.text
    assert listed.json()["warnings"] == []
    assert len(listed.json()["items"]) == 2


def test_a_second_organization_cannot_read_or_replace_prerequisites(client: TestClient) -> None:
    login(client, "author@acme.test")
    foundation = _publish(client, f"pre-foreign-{uuid4().hex[:8]}", "Foundations")
    advanced = _draft(client, f"adv-foreign-{uuid4().hex[:8]}", "Advanced")
    stored = client.put(
        f"/api/v1/challenge-versions/{advanced['versionId']}/prerequisites",
        json={"prerequisiteVersionIds": [foundation["versionId"]]},
    )
    assert stored.status_code == 200, stored.text
    globex = join_organization("author@acme.test", "globex", "challenge_author")
    login(client, "author@acme.test")
    assert client.post("/api/v1/me/organization", json={"organizationId": globex}).status_code == 200
    assert client.get(f"/api/v1/challenge-versions/{advanced['versionId']}").status_code == 404
    hidden = client.put(
        f"/api/v1/challenge-versions/{advanced['versionId']}/prerequisites",
        json={"prerequisiteVersionIds": [foundation["versionId"]]},
    )
    assert hidden.status_code == 404

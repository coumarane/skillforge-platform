from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from tests.helpers import login


def _window() -> dict[str, str]:
    now = datetime.now(UTC)
    return {
        "windowStart": (now - timedelta(minutes=5)).isoformat(),
        "windowEnd": (now + timedelta(hours=2)).isoformat(),
    }


def _candidate(client: TestClient) -> None:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": "validate-choice",
            "type": "single_choice",
            "title": "Primary key",
            "instructionsMarkdown": "Choose one.",
            "difficulty": "beginner",
            "options": [{"id": "a", "markdown": "A"}, {"id": "b", "markdown": "B"}],
            "correctOptionIds": ["a"],
        },
    )
    version_id = created.json()["versionId"]
    client.post(f"/api/v1/challenge-versions/{version_id}:publish")
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Screen", "durationSeconds": 1800, **_window()},
    )
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event.json()["eventId"], "email": "ada.lovelace@example.test", "displayName": "Ada Lovelace"},
    )
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]


def _assert_validation(response) -> None:
    assert response.status_code == 422, response.text
    body = response.json()
    assert body["type"] == "urn:skillforge:problem:validation"
    assert body["errors"]
    assert all(item["field"].startswith("/") for item in body["errors"])
    assert "secret-window" not in response.text
    assert "not-a-uuid" not in response.text
    assert "raw-invitation-token" not in response.text


def test_malformed_bodies_return_422_for_every_body_taking_route(client: TestClient) -> None:
    _assert_validation(client.post("/api/v1/auth/dev-login", json={"email": 1}))
    _assert_validation(client.post("/api/v1/invitations:redeem", json={"token": {"secret": "raw-invitation-token"}}))

    staff_routes = (
        ("POST", "/api/v1/me/organization", "recruiter@acme.test", {"organizationId": 1}),
        ("POST", "/api/v1/challenges", "author@acme.test", {"slug": "x"}),
        (
            "POST",
            "/api/v1/events",
            "recruiter@acme.test",
            {"challengeVersionId": "not-a-uuid", "title": "x", "windowStart": "secret-window", "windowEnd": "secret-window"},
        ),
        ("POST", "/api/v1/invitations", "recruiter@acme.test", {"eventId": "not-a-uuid"}),
        ("POST", f"/api/v1/events/{uuid4()}:cancel", "recruiter@acme.test", {"cancelInProgress": "nope"}),
        (
            "POST",
            f"/api/v1/events/{uuid4()}:reschedule",
            "recruiter@acme.test",
            {"windowStart": "secret-window", "windowEnd": "secret-window"},
        ),
        ("PATCH", f"/api/v1/assignments/{uuid4()}", "recruiter@acme.test", {"accommodationSeconds": "nope"}),
        ("POST", "/api/v1/candidates", "recruiter@acme.test", {"email": 1}),
        ("POST", "/api/v1/positions", "recruiter@acme.test", {"title": 1}),
        ("POST", "/api/v1/teams", "admin@acme.test", {"name": 1}),
        ("POST", "/api/v1/challenge-categories", "author@acme.test", {"name": 1}),
        ("POST", "/api/v1/assessments", "recruiter@acme.test", {"title": 1}),
        ("PATCH", f"/api/v1/assessments/{uuid4()}", "recruiter@acme.test", {"title": "x"}),
        ("POST", f"/api/v1/assessments/{uuid4()}/items", "recruiter@acme.test", {"challengeVersionId": "not-a-uuid", "weight": 1}),
        ("POST", "/api/v1/organizations", "admin@acme.test", {"slug": 1, "name": "x"}),
        ("POST", "/api/v1/break-glass", "admin@acme.test", {"organizationId": "not-a-uuid", "reason": "short", "durationMinutes": 15}),
        ("POST", "/api/v1/manual-reviews", "admin@acme.test", {"score": "nope"}),
        ("POST", f"/api/v1/attempts/{uuid4()}:observation", "interviewer@acme.test", {"enabled": "maybe"}),
    )
    for method, path, email, payload in staff_routes:
        login(client, email)
        _assert_validation(client.request(method, path, json=payload))

    _candidate(client)
    _assert_validation(client.post("/api/v1/attempts", json={}))
    _assert_validation(client.put(f"/api/v1/attempts/{uuid4()}/items/{uuid4()}/draft", json={"draftVersion": "x"}))
    _assert_validation(client.post(f"/api/v1/attempts/{uuid4()}/workspace", json={"spec": "nope"}))


def test_malformed_path_id_returns_422(client: TestClient) -> None:
    login(client, "recruiter@acme.test")
    response = client.get("/api/v1/attempts/not-a-uuid")
    assert response.status_code == 422, response.text
    assert response.json()["type"] == "urn:skillforge:problem:validation"
    assert response.json()["errors"][0]["field"] == "/attempt_id"

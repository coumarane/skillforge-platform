from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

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


def _publish_choice(client: TestClient) -> str:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"deadline-{uuid4().hex[:8]}",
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


def _invite(client: TestClient, version_id: str, *, accommodation_seconds: int = 0) -> dict[str, str]:
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Deadline", "durationSeconds": 1800, **_window()},
    )
    assert event.status_code == 200, event.text
    invited = client.post(
        "/api/v1/invitations",
        json={
            "eventId": event.json()["eventId"],
            "email": f"deadline-{uuid4().hex[:8]}@example.test",
            "displayName": "Deadline",
            "accommodationSeconds": accommodation_seconds,
        },
    )
    assert invited.status_code == 200, invited.text
    return {"token": invited.json()["token"], "assignmentId": invited.json()["assignmentId"]}


def _redeem(client: TestClient, token: str) -> None:
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": token})
    assert redeemed.status_code == 200, redeemed.text
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]


def _remaining(view: dict) -> float:
    deadline = datetime.fromisoformat(view["serverDeadlineAt"])
    server_now = datetime.fromisoformat(view["serverNow"])
    return (deadline - server_now).total_seconds()


def test_deadline_includes_accommodation_and_ignores_client_deadline(client: TestClient) -> None:
    version_id = _publish_choice(client)
    invited = _invite(client, version_id, accommodation_seconds=600)
    _redeem(client, invited["token"])
    rejected = client.post(
        "/api/v1/attempts",
        json={
            "assignmentId": invited["assignmentId"],
            "serverDeadlineAt": "2099-01-01T00:00:00Z",
        },
    )
    assert rejected.status_code == 422, rejected.text
    started = client.post("/api/v1/attempts", json={"assignmentId": invited["assignmentId"]})
    assert started.status_code == 200, started.text
    view = client.get(f"/api/v1/attempts/{started.json()['attemptId']}")
    assert view.status_code == 200, view.text
    remaining = _remaining(view.json())
    assert 2300 <= remaining <= 2400
    with get_migration_engine().begin() as connection:
        row = (
            connection.execute(
                text("SELECT server_started_at, server_deadline_at FROM attempts WHERE id = :id"),
                {"id": UUID(started.json()["attemptId"])},
            )
            .mappings()
            .one()
        )
    expected = row["server_started_at"] + timedelta(seconds=1800 + 600)
    assert abs((row["server_deadline_at"] - expected).total_seconds()) < 1


def test_later_accommodation_extends_an_open_attempt(client: TestClient) -> None:
    version_id = _publish_choice(client)
    invited = _invite(client, version_id, accommodation_seconds=0)
    _redeem(client, invited["token"])
    started = client.post("/api/v1/attempts", json={"assignmentId": invited["assignmentId"]})
    assert started.status_code == 200, started.text
    attempt_id = started.json()["attemptId"]
    before = client.get(f"/api/v1/attempts/{attempt_id}").json()
    recruiter = TestClient(client.app)
    login(recruiter, "recruiter@acme.test")
    extended = recruiter.patch(
        f"/api/v1/assignments/{invited['assignmentId']}",
        json={"accommodationSeconds": 900},
    )
    assert extended.status_code == 200, extended.text
    shortened = recruiter.patch(
        f"/api/v1/assignments/{invited['assignmentId']}",
        json={"accommodationSeconds": 30},
    )
    assert shortened.status_code == 409, shortened.text
    after = client.get(f"/api/v1/attempts/{attempt_id}").json()
    assert datetime.fromisoformat(after["serverDeadlineAt"]) > datetime.fromisoformat(before["serverDeadlineAt"])
    remaining = _remaining(after)
    assert 2600 <= remaining <= 2700
    denied = client.patch(
        f"/api/v1/assignments/{invited['assignmentId']}",
        json={"accommodationSeconds": 1200},
    )
    assert denied.status_code == 403, denied.text


def test_foreign_assignment_accommodation_is_hidden(client: TestClient) -> None:
    version_id = _publish_choice(client)
    invited = _invite(client, version_id)
    join_organization("recruiter@acme.test", "globex", "recruiter")
    login(client, "recruiter@acme.test")
    with get_migration_engine().begin() as connection:
        globex_id = str(connection.execute(text("SELECT id FROM organizations WHERE slug = 'globex'")).scalar_one())
    assert client.post("/api/v1/me/organization", json={"organizationId": globex_id}).status_code == 200
    hidden = client.patch(
        f"/api/v1/assignments/{invited['assignmentId']}",
        json={"accommodationSeconds": 120},
    )
    assert hidden.status_code == 404, hidden.text

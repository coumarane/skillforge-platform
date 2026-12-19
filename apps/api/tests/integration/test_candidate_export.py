"""Candidate export returns one candidate's profile, answers and published scores."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import drain_evaluations, join_organization, login

from skillforge.db import get_migration_engine

SOLUTION_MARKERS = ("correctOptionIds", "hiddenTests", "answerKey")


def _window() -> dict[str, str]:
    now = datetime.now(UTC)
    return {
        "windowStart": (now - timedelta(minutes=5)).isoformat(),
        "windowEnd": (now + timedelta(hours=2)).isoformat(),
    }


def _submitted_attempt(client: TestClient, email: str) -> dict[str, str]:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"export-{uuid4().hex[:8]}",
            "type": "single_choice",
            "title": "Primary key",
            "instructionsMarkdown": "Choose one.",
            "options": [{"id": "a", "markdown": "A"}, {"id": "b", "markdown": "B"}],
            "correctOptionIds": ["a"],
        },
    )
    version_id = created.json()["versionId"]
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Export screen", "durationSeconds": 1800, **_window()},
    )
    invited = client.post("/api/v1/invitations", json={"eventId": event.json()["eventId"], "email": email, "displayName": "Export"})
    assert invited.status_code == 200, invited.text
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    assert redeemed.status_code == 200, redeemed.text
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
    attempt_id = started.json()["attemptId"]
    view = client.get(f"/api/v1/attempts/{attempt_id}").json()
    item = view["items"][0]
    saved = client.put(
        f"/api/v1/attempts/{attempt_id}/items/{item['id']}/draft",
        json={"draft": {"optionId": "a"}, "draftVersion": item["draftVersion"]},
    )
    assert saved.status_code == 200, saved.text
    assert client.post(f"/api/v1/attempts/{attempt_id}:submit").status_code == 200
    drain_evaluations()
    with get_migration_engine().begin() as connection:
        candidate_id = connection.execute(
            text("SELECT candidate_id FROM attempts WHERE id = :id"),
            {"id": attempt_id},
        ).scalar_one()
    return {
        "attemptId": attempt_id,
        "assignmentId": invited.json()["assignmentId"],
        "candidateId": str(candidate_id),
        "email": email,
    }


def test_export_returns_own_profile_answers_and_published_scores(client: TestClient) -> None:
    first = _submitted_attempt(client, f"export-a-{uuid4().hex[:8]}@example.test")
    second = _submitted_attempt(client, f"export-b-{uuid4().hex[:8]}@example.test")
    login(client, "recruiter@acme.test")
    published = client.post(f"/api/v1/attempts/{first['attemptId']}/report:publish")
    assert published.status_code == 200, published.text

    login(client, "admin@acme.test")
    exported = client.post(f"/api/v1/candidates/{first['candidateId']}:export")
    assert exported.status_code == 200, exported.text
    body = exported.json()
    encoded = exported.text
    assert body["candidate"]["id"] == first["candidateId"]
    assert body["candidate"]["email"] == first["email"]
    assert [row["id"] for row in body["assignments"]] == [first["assignmentId"]]
    assert body["submissions"][0]["attemptId"] == first["attemptId"]
    assert body["submissions"][0]["payload"]["optionId"] == "a"
    assert body["publishedScores"][0]["attemptId"] == first["attemptId"]
    assert body["publishedScores"][0]["scoreTotal"] == published.json()["snapshot"]["scoreTotal"]
    assert second["candidateId"] not in encoded
    assert second["email"] not in encoded
    assert second["attemptId"] not in encoded
    for marker in SOLUTION_MARKERS:
        assert marker not in encoded
    with get_migration_engine().begin() as connection:
        audit = (
            connection.execute(
                text(
                    """
                    SELECT action, resource_id, metadata::text AS metadata
                    FROM audit_events
                    WHERE action = 'candidate.export' AND resource_id = :id
                    """
                ),
                {"id": first["candidateId"]},
            )
            .mappings()
            .one()
        )
    assert audit["resource_id"] == first["candidateId"]
    assert first["email"] not in (audit["metadata"] or "")
    assert "Export" not in (audit["metadata"] or "")


def test_candidate_session_exports_only_itself(client: TestClient) -> None:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"export-self-{uuid4().hex[:8]}",
            "type": "single_choice",
            "title": "Primary key",
            "instructionsMarkdown": "Choose one.",
            "options": [{"id": "a", "markdown": "A"}, {"id": "b", "markdown": "B"}],
            "correctOptionIds": ["a"],
        },
    )
    version_id = created.json()["versionId"]
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Export self", "durationSeconds": 1800, **_window()},
    )
    first = client.post(
        "/api/v1/invitations",
        json={"eventId": event.json()["eventId"], "email": f"self-{uuid4().hex[:8]}@example.test"},
    )
    second = client.post(
        "/api/v1/invitations",
        json={"eventId": event.json()["eventId"], "email": f"other-{uuid4().hex[:8]}@example.test"},
    )
    with get_migration_engine().begin() as connection:
        first_candidate = connection.execute(
            text("SELECT candidate_id FROM assignments WHERE id = :id"),
            {"id": first.json()["assignmentId"]},
        ).scalar_one()
        second_candidate = connection.execute(
            text("SELECT candidate_id FROM assignments WHERE id = :id"),
            {"id": second.json()["assignmentId"]},
        ).scalar_one()
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": first.json()["token"]})
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    exported = client.post(f"/api/v1/candidates/{first_candidate}:export")
    assert exported.status_code == 200, exported.text
    assert exported.json()["candidate"]["id"] == str(first_candidate)
    hidden = client.post(f"/api/v1/candidates/{second_candidate}:export")
    assert hidden.status_code == 404


def test_a_second_organization_cannot_export_the_candidate(client: TestClient) -> None:
    exported_target = _submitted_attempt(client, f"export-foreign-{uuid4().hex[:8]}@example.test")
    globex = join_organization("admin@acme.test", "globex", "organization_administrator")
    login(client, "admin@acme.test")
    assert client.post("/api/v1/me/organization", json={"organizationId": globex}).status_code == 200
    hidden = client.post(f"/api/v1/candidates/{exported_target['candidateId']}:export")
    assert hidden.status_code == 404

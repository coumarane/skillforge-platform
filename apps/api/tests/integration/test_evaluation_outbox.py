"""Submit commits the outbox. Scoring happens later and is safe to repeat."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import drain_evaluations, login

from skillforge.db import get_migration_engine


def _window() -> dict[str, str]:
    now = datetime.now(UTC)
    return {
        "windowStart": (now - timedelta(minutes=5)).isoformat(),
        "windowEnd": (now + timedelta(hours=2)).isoformat(),
    }


def _submitted_choice(client: TestClient, slug: str, email: str) -> str:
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
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Outbox", "durationSeconds": 1800, **_window()},
    )
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event.json()["eventId"], "email": email, "displayName": "Candidate"},
    )
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
    attempt_id = started.json()["attemptId"]
    view = client.get(f"/api/v1/attempts/{attempt_id}").json()
    saved = client.put(
        f"/api/v1/attempts/{attempt_id}/items/{view['items'][0]['id']}/draft",
        json={"draft": {"optionId": "a"}, "draftVersion": view["items"][0]["draftVersion"]},
    )
    assert saved.status_code == 200, saved.text
    submitted = client.post(f"/api/v1/attempts/{attempt_id}:submit")
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["state"] == "submitted"
    assert "scoreTotal" not in submitted.json()
    return attempt_id


def test_submit_leaves_evaluation_on_the_outbox_until_the_worker_runs(client: TestClient) -> None:
    attempt_id = _submitted_choice(client, "outbox-kill", "outbox@example.test")
    with get_migration_engine().begin() as connection:
        attempt = (
            connection.execute(
                text("SELECT state, score_total FROM attempts WHERE id = :id"),
                {"id": attempt_id},
            )
            .mappings()
            .one()
        )
        evaluations = connection.execute(
            text(
                """
                SELECT count(*) FROM evaluations e
                JOIN attempt_items i ON i.id = e.attempt_item_id
                WHERE i.attempt_id = :id
                """
            ),
            {"id": attempt_id},
        ).scalar_one()
        outbox = (
            connection.execute(
                text(
                    """
                SELECT published_at, dead_lettered_at FROM outbox_messages
                WHERE event_type = 'evaluation.requested' AND payload->>'attemptId' = :id
                """
                ),
                {"id": attempt_id},
            )
            .mappings()
            .one()
        )
    assert attempt["state"] == "submitted"
    assert attempt["score_total"] is None
    assert evaluations == 0
    assert outbox["published_at"] is None
    assert outbox["dead_lettered_at"] is None

    assert drain_evaluations() == 1
    with get_migration_engine().begin() as connection:
        scored = (
            connection.execute(
                text("SELECT state, score_total FROM attempts WHERE id = :id"),
                {"id": attempt_id},
            )
            .mappings()
            .one()
        )
        published = connection.execute(
            text(
                """
                SELECT published_at FROM outbox_messages
                WHERE event_type = 'evaluation.requested' AND payload->>'attemptId' = :id
                """
            ),
            {"id": attempt_id},
        ).scalar_one()
        rows = connection.execute(
            text(
                """
                SELECT count(*) FROM evaluations e
                JOIN attempt_items i ON i.id = e.attempt_item_id
                WHERE i.attempt_id = :id
                """
            ),
            {"id": attempt_id},
        ).scalar_one()
    assert scored["state"] == "evaluated"
    assert float(scored["score_total"]) == 1.0
    assert published is not None
    assert rows == 1

    assert drain_evaluations() == 0
    with get_migration_engine().begin() as connection:
        again = connection.execute(
            text(
                """
                SELECT count(*) FROM evaluations e
                JOIN attempt_items i ON i.id = e.attempt_item_id
                WHERE i.attempt_id = :id
                """
            ),
            {"id": attempt_id},
        ).scalar_one()
        total = connection.execute(text("SELECT score_total FROM attempts WHERE id = :id"), {"id": attempt_id}).scalar_one()
    assert again == 1
    assert float(total) == 1.0

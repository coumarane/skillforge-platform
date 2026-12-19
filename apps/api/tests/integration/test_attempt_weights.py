"""Attempt totals follow criterion and item weights. Unscored required rows stay incomplete."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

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


def _publish_rubric(client: TestClient, slug: str) -> str:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": slug,
            "type": "scenario",
            "title": "Incident write-up",
            "instructionsMarkdown": "Describe the failure.",
            "criteria": [
                {"key": "clarity", "name": "Clarity", "weight": "2", "maxScore": "5"},
                {"key": "depth", "name": "Depth", "weight": "3", "maxScore": "5"},
            ],
        },
    )
    version_id = created.json()["versionId"]
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    return version_id


def _attempt_totals(attempt_id: str) -> tuple[object, object]:
    with get_migration_engine().begin() as connection:
        row = (
            connection.execute(
                text("SELECT score_total, score_max FROM attempts WHERE id = :id"),
                {"id": attempt_id},
            )
            .mappings()
            .one()
        )
    return row["score_total"], row["score_max"]


def test_weighted_item_scores_sum_into_the_attempt_total(client: TestClient) -> None:
    first = _publish_choice(client, f"weight-a-{uuid4().hex[:8]}")
    second = _publish_choice(client, f"weight-b-{uuid4().hex[:8]}")
    login(client, "recruiter@acme.test")
    template = client.post(
        "/api/v1/assessments",
        json={"title": "Weighted screen", "durationSeconds": 1800, "randomizeOrder": False},
    )
    assert template.status_code == 200, template.text
    assessment_id = template.json()["id"]
    assert (
        client.post(
            f"/api/v1/assessments/{assessment_id}/items",
            json={"challengeVersionId": first, "weight": 1},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/api/v1/assessments/{assessment_id}/items",
            json={"challengeVersionId": second, "weight": 2},
        ).status_code
        == 200
    )
    event = client.post(
        "/api/v1/events",
        json={"assessmentId": assessment_id, "title": "Weighted screen", **_window()},
    )
    assert event.status_code == 200, event.text
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event.json()["eventId"], "email": "weights@example.test", "displayName": "Weights"},
    )
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
    attempt_id = started.json()["attemptId"]
    view = client.get(f"/api/v1/attempts/{attempt_id}").json()
    for item in view["items"]:
        saved = client.put(
            f"/api/v1/attempts/{attempt_id}/items/{item['id']}/draft",
            json={"draft": {"optionId": "a"}, "draftVersion": item["draftVersion"]},
        )
        assert saved.status_code == 200, saved.text
    submitted = client.post(f"/api/v1/attempts/{attempt_id}:submit")
    assert submitted.status_code == 200, submitted.text
    drain_evaluations()
    total, maximum = _attempt_totals(attempt_id)
    # Each correct choice scores 1. Default criterion weight equals max score 1.
    # Item weights 1 and 2 produce 1 + 2 = 3.
    assert float(total) == 3.0
    assert float(maximum) == 3.0


def test_unscored_required_manual_criteria_leave_the_total_incomplete(client: TestClient) -> None:
    version_id = _publish_rubric(client, f"weight-rubric-{uuid4().hex[:8]}")
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Write-up", "durationSeconds": 1800, **_window()},
    )
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event.json()["eventId"], "email": "rubric-weight@example.test", "displayName": "Rubric"},
    )
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
    attempt_id = started.json()["attemptId"]
    view = client.get(f"/api/v1/attempts/{attempt_id}").json()
    item_id = view["items"][0]["id"]
    saved = client.put(
        f"/api/v1/attempts/{attempt_id}/items/{item_id}/draft",
        json={"draft": {"text": "The deploy rolled out a bad config."}, "draftVersion": view["items"][0]["draftVersion"]},
    )
    assert saved.status_code == 200, saved.text
    assert client.post(f"/api/v1/attempts/{attempt_id}:submit").status_code == 200
    drain_evaluations()
    total, maximum = _attempt_totals(attempt_id)
    assert total is None
    assert maximum is None

    login(client, "interviewer@acme.test")
    listed = client.get(f"/api/v1/attempts/{attempt_id}/items/{item_id}/evaluations")
    criteria = {row["key"]: row for row in listed.json()["criteria"]}
    first = client.post(
        "/api/v1/manual-reviews",
        json={
            "attemptId": attempt_id,
            "itemId": item_id,
            "criterionId": criteria["clarity"]["id"],
            "score": "3",
            "comments": "Readable.",
        },
    )
    assert first.status_code == 200, first.text
    total, maximum = _attempt_totals(attempt_id)
    assert total is None
    assert maximum is None

    second = client.post(
        "/api/v1/manual-reviews",
        json={
            "attemptId": attempt_id,
            "itemId": item_id,
            "criterionId": criteria["depth"]["id"],
            "score": "4",
            "comments": "Covered the rollback.",
        },
    )
    assert second.status_code == 200, second.text
    total, maximum = _attempt_totals(attempt_id)
    # (3*2 + 4*3) * item weight 1 / (2+3) = 3.60
    assert float(total) == 3.6
    assert float(maximum) == 5.0

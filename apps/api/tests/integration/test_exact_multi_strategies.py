"""Exact-match and multiple-answer scores are computed on the server and visible to staff."""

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


def _publish(
    client: TestClient,
    *,
    slug: str,
    type_key: str,
    correct: list[str],
    scoring: str = "all_or_nothing",
) -> str:
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": slug,
            "type": type_key,
            "title": slug,
            "instructionsMarkdown": "Answer.",
            "options": [
                {"id": "a", "markdown": "A"},
                {"id": "b", "markdown": "B"},
                {"id": "c", "markdown": "C"},
            ],
            "correctOptionIds": correct,
            "scoring": scoring,
        },
    )
    assert created.status_code == 200, created.text
    version_id = created.json()["versionId"]
    published = client.post(f"/api/v1/challenge-versions/{version_id}:publish")
    assert published.status_code == 200, published.text
    return version_id


def _start_attempt(client: TestClient, version_id: str, email: str) -> tuple[str, str, str]:
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Score", "durationSeconds": 1800, **_window()},
    )
    assert event.status_code == 200, event.text
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event.json()["eventId"], "email": email, "displayName": "Candidate"},
    )
    assert invited.status_code == 200, invited.text
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    assert redeemed.status_code == 200, redeemed.text
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
    assert started.status_code == 200, started.text
    attempt_id = started.json()["attemptId"]
    view = client.get(f"/api/v1/attempts/{attempt_id}")
    assert view.status_code == 200, view.text
    return attempt_id, view.json()["items"][0]["id"], redeemed.cookies["sf_csrf"]


def test_exact_match_score_is_server_side_and_visible_to_the_interviewer(client: TestClient) -> None:
    login(client, "author@acme.test")
    version_id = _publish(client, slug="exact-visible", type_key="single_choice", correct=["a"])
    attempt_id, item_id, _csrf = _start_attempt(client, version_id, "exact@example.test")
    saved = client.put(
        f"/api/v1/attempts/{attempt_id}/items/{item_id}/draft",
        json={"draft": {"optionId": "b", "score": 1, "scoreTotal": 1}, "draftVersion": 1},
    )
    assert saved.status_code == 200, saved.text
    view = client.get(f"/api/v1/attempts/{attempt_id}").json()
    assert view["items"][0]["draft"] == {"optionId": "b"}
    submitted = client.post(f"/api/v1/attempts/{attempt_id}:submit")
    assert submitted.status_code == 200, submitted.text
    assert submitted.json()["state"] == "submitted"
    drain_evaluations()
    denied = client.get(f"/api/v1/attempts/{attempt_id}/items/{item_id}/evaluations")
    assert denied.status_code == 403

    login(client, "interviewer@acme.test")
    listed = client.get(f"/api/v1/attempts/{attempt_id}/items/{item_id}/evaluations")
    assert listed.status_code == 200, listed.text
    body = listed.json()
    assert "correctOptionIds" not in listed.text
    assert len(body["evaluations"]) == 1
    row = body["evaluations"][0]
    assert row["score"] == 0.0
    assert row["maxScore"] == 1.0
    assert row["strategyKey"] == "exact_match"
    assert row["strategyVersion"] == "1"
    assert row["state"] == "succeeded"
    assert row["official"] is True
    assert row["evidence"] == {"matched": False}

    login(client, "recruiter@acme.test")
    monitored = client.get(f"/api/v1/attempts/{attempt_id}/items/{item_id}/evaluations")
    assert monitored.status_code == 200, monitored.text
    assert monitored.json()["evaluations"][0]["strategyKey"] == "exact_match"


def test_multiple_answer_modes_follow_the_criterion_config(client: TestClient) -> None:
    login(client, "author@acme.test")
    all_or_nothing = _publish(
        client,
        slug="multi-all",
        type_key="multiple_choice",
        correct=["a", "b"],
        scoring="all_or_nothing",
    )
    proportional = _publish(
        client,
        slug="multi-partial",
        type_key="multiple_choice",
        correct=["a", "b"],
        scoring="proportional",
    )

    attempt_id, item_id, _csrf = _start_attempt(client, all_or_nothing, "all@example.test")
    saved = client.put(
        f"/api/v1/attempts/{attempt_id}/items/{item_id}/draft",
        json={"draft": {"optionIds": ["a"], "score": 1}, "draftVersion": 1},
    )
    assert saved.status_code == 200, saved.text
    submitted = client.post(f"/api/v1/attempts/{attempt_id}:submit")
    assert submitted.status_code == 200, submitted.text
    drain_evaluations()
    login(client, "interviewer@acme.test")
    listed = client.get(f"/api/v1/attempts/{attempt_id}/items/{item_id}/evaluations")
    assert listed.status_code == 200, listed.text
    row = listed.json()["evaluations"][0]
    assert row["strategyKey"] == "multi_match"
    assert row["strategyVersion"] == "1"
    assert row["score"] == 0.0
    assert row["maxScore"] == 1.0
    assert row["evidence"]["scoring"] == "all_or_nothing"

    attempt_id, item_id, _csrf = _start_attempt(client, proportional, "partial@example.test")
    saved = client.put(
        f"/api/v1/attempts/{attempt_id}/items/{item_id}/draft",
        json={"draft": {"optionIds": ["a"], "score": 1}, "draftVersion": 1},
    )
    assert saved.status_code == 200, saved.text
    submitted = client.post(f"/api/v1/attempts/{attempt_id}:submit")
    assert submitted.status_code == 200, submitted.text
    drain_evaluations()
    login(client, "interviewer@acme.test")
    listed = client.get(f"/api/v1/attempts/{attempt_id}/items/{item_id}/evaluations")
    assert listed.status_code == 200, listed.text
    row = listed.json()["evaluations"][0]
    assert row["score"] == 0.5
    assert row["maxScore"] == 1.0
    assert row["strategyKey"] == "multi_match"
    assert row["evidence"]["scoring"] == "proportional"
    assert "correctOptionIds" not in listed.text


def test_cross_tenant_evaluations_are_hidden(client: TestClient) -> None:
    login(client, "author@acme.test")
    version_id = _publish(client, slug="eval-tenant", type_key="single_choice", correct=["a"])
    attempt_id, item_id, _csrf = _start_attempt(client, version_id, "tenant@example.test")
    client.put(
        f"/api/v1/attempts/{attempt_id}/items/{item_id}/draft",
        json={"draft": {"optionId": "a"}, "draftVersion": 1},
    )
    assert client.post(f"/api/v1/attempts/{attempt_id}:submit").status_code == 200
    drain_evaluations()

    with get_migration_engine().begin() as connection:
        org_id = connection.execute(text("SELECT gen_random_uuid()")).scalar_one()
        user_id = connection.execute(text("SELECT gen_random_uuid()")).scalar_one()
        role_id = connection.execute(text("SELECT id FROM roles WHERE key = 'interviewer'")).scalar_one()
        connection.execute(
            text("INSERT INTO organizations (id, slug, name, status) VALUES (:id, 'eval-other', 'Other', 'active')"),
            {"id": org_id},
        )
        connection.execute(
            text(
                """
                INSERT INTO users (id, issuer, subject, email, display_name)
                VALUES (:id, 'https://local.skillforge', 'eval-other@acme.test', 'eval-other@acme.test', 'Other')
                """
            ),
            {"id": user_id},
        )
        membership_id = connection.execute(text("SELECT gen_random_uuid()")).scalar_one()
        connection.execute(
            text(
                """
                INSERT INTO organization_memberships (id, organization_id, user_id, status)
                VALUES (:id, :organization_id, :user_id, 'active')
                """
            ),
            {"id": membership_id, "organization_id": org_id, "user_id": user_id},
        )
        connection.execute(
            text(
                """
                INSERT INTO membership_roles (membership_id, role_id, organization_id)
                VALUES (:membership_id, :role_id, :organization_id)
                """
            ),
            {"membership_id": membership_id, "role_id": role_id, "organization_id": org_id},
        )

    login(client, "eval-other@acme.test")
    hidden = client.get(f"/api/v1/attempts/{attempt_id}/items/{item_id}/evaluations")
    assert hidden.status_code == 404

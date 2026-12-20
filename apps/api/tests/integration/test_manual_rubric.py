"""Manual rubric rows store the reviewer, keep earlier scores, and gate publication."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from tests.helpers import drain_evaluations, login


def _window() -> dict[str, str]:
    now = datetime.now(UTC)
    return {
        "windowStart": (now - timedelta(minutes=5)).isoformat(),
        "windowEnd": (now + timedelta(hours=2)).isoformat(),
    }


def _publish_rubric(client: TestClient, slug: str) -> str:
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
    assert created.status_code == 200, created.text
    version_id = created.json()["versionId"]
    published = client.post(f"/api/v1/challenge-versions/{version_id}:publish")
    assert published.status_code == 200, published.text
    return version_id


def _submitted_attempt(client: TestClient, version_id: str, email: str) -> tuple[str, str]:
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Write-up", "durationSeconds": 1800, **_window()},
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
    view = client.get(f"/api/v1/attempts/{attempt_id}").json()
    item_id = view["items"][0]["id"]
    saved = client.put(
        f"/api/v1/attempts/{attempt_id}/items/{item_id}/draft",
        json={"draft": {"text": "The deploy rolled out a bad config."}, "draftVersion": view["items"][0]["draftVersion"]},
    )
    assert saved.status_code == 200, saved.text
    submitted = client.post(f"/api/v1/attempts/{attempt_id}:submit")
    assert submitted.status_code == 200, submitted.text
    drain_evaluations()
    return attempt_id, item_id


def test_each_rubric_row_stores_the_reviewer_and_keeps_the_previous_score(client: TestClient) -> None:
    login(client, "author@acme.test")
    version_id = _publish_rubric(client, "manual-rows")
    attempt_id, item_id = _submitted_attempt(client, version_id, "rubric-score@example.test")

    login(client, "interviewer@acme.test")
    listed = client.get(f"/api/v1/attempts/{attempt_id}/items/{item_id}/evaluations")
    assert listed.status_code == 200, listed.text
    criteria = {row["key"]: row for row in listed.json()["criteria"]}
    assert set(criteria) == {"clarity", "depth"}
    missing = client.post(
        "/api/v1/manual-reviews",
        json={"attemptId": attempt_id, "itemId": item_id, "score": "3", "comments": "Needs a row."},
    )
    assert missing.status_code == 422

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
    interviewer_id = client.get("/api/v1/me").json()["userId"]
    assert first.json()["reviewerUserId"] == interviewer_id
    assert first.json()["criterionId"] == criteria["clarity"]["id"]
    assert first.json()["createdAt"]
    blocked = client.post(f"/api/v1/attempts/{attempt_id}/report:publish")
    assert blocked.status_code == 409

    depth = client.post(
        "/api/v1/manual-reviews",
        json={
            "attemptId": attempt_id,
            "itemId": item_id,
            "criterionId": criteria["depth"]["id"],
            "score": "4",
            "comments": "Covered the rollback.",
        },
    )
    assert depth.status_code == 200, depth.text

    login(client, "admin@acme.test")
    second = client.post(
        "/api/v1/manual-reviews",
        json={
            "attemptId": attempt_id,
            "itemId": item_id,
            "criterionId": criteria["clarity"]["id"],
            "score": "5",
            "comments": "Clear after a second read.",
        },
    )
    assert second.status_code == 200, second.text
    admin_id = client.get("/api/v1/me").json()["userId"]
    assert second.json()["reviewerUserId"] == admin_id

    login(client, "interviewer@acme.test")
    history = client.get(f"/api/v1/attempts/{attempt_id}/items/{item_id}/evaluations")
    assert history.status_code == 200, history.text
    reviews = history.json()["manualReviews"]
    clarity_rows = [row for row in reviews if row["criterionId"] == criteria["clarity"]["id"]]
    assert len(clarity_rows) == 2
    assert clarity_rows[0]["score"] == 3.0
    assert clarity_rows[0]["official"] is False
    assert clarity_rows[0]["reviewerUserId"] == interviewer_id
    assert clarity_rows[1]["score"] == 5.0
    assert clarity_rows[1]["official"] is True
    assert clarity_rows[1]["reviewerUserId"] == admin_id
    published = client.post(f"/api/v1/attempts/{attempt_id}/report:publish")
    assert published.status_code == 200, published.text
    assert published.json()["snapshot"]["scoreTotal"] is not None


def test_manual_score_is_rejected_before_submit_and_hidden_from_candidates(client: TestClient) -> None:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": "manual-open",
            "type": "free_text",
            "title": "Notes",
            "instructionsMarkdown": "Write.",
            "rubricMax": "5",
        },
    )
    version_id = created.json()["versionId"]
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Open", "durationSeconds": 1800, **_window()},
    )
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event.json()["eventId"], "email": "open-rubric@example.test", "displayName": "Open"},
    )
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
    attempt_id = started.json()["attemptId"]
    item_id = client.get(f"/api/v1/attempts/{attempt_id}").json()["items"][0]["id"]
    denied = client.post(
        "/api/v1/manual-reviews",
        json={"attemptId": attempt_id, "itemId": item_id, "score": "5"},
    )
    assert denied.status_code == 403
    hidden = client.get(f"/api/v1/attempts/{attempt_id}/items/{item_id}/evaluations")
    assert hidden.status_code == 403

    login(client, "interviewer@acme.test")
    early = client.post(
        "/api/v1/manual-reviews",
        json={"attemptId": attempt_id, "itemId": item_id, "score": "5", "comments": "Too soon."},
    )
    assert early.status_code == 409

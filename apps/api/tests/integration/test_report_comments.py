"""Published reports list descriptive skill strengths and only the comments the publisher chose."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from tests.helpers import drain_evaluations, join_organization, login


def _window() -> dict[str, str]:
    now = datetime.now(UTC)
    return {
        "windowStart": (now - timedelta(minutes=5)).isoformat(),
        "windowEnd": (now + timedelta(hours=2)).isoformat(),
    }


def _publish_choice(client: TestClient, slug: str, skill: str) -> str:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": slug,
            "type": "single_choice",
            "title": skill,
            "instructionsMarkdown": "Choose one.",
            "options": [{"id": "a", "markdown": "A"}, {"id": "b", "markdown": "B"}],
            "correctOptionIds": ["a"],
            "skills": [skill],
        },
    )
    assert created.status_code == 200, created.text
    version_id = created.json()["versionId"]
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    return version_id


def _submitted_skill_attempt(client: TestClient) -> tuple[str, str]:
    sql_version = _publish_choice(client, f"list-sql-{uuid4().hex[:8]}", "sql")
    python_version = _publish_choice(client, f"list-py-{uuid4().hex[:8]}", "python")
    login(client, "recruiter@acme.test")
    template = client.post(
        "/api/v1/assessments",
        json={"title": "Skill listing", "durationSeconds": 1800, "randomizeOrder": False},
    )
    assessment_id = template.json()["id"]
    for version_id in (sql_version, python_version):
        added = client.post(
            f"/api/v1/assessments/{assessment_id}/items",
            json={"challengeVersionId": version_id, "weight": 1},
        )
        assert added.status_code == 200, added.text
    event = client.post("/api/v1/events", json={"assessmentId": assessment_id, "title": "Skill listing", **_window()})
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event.json()["eventId"], "email": f"list-{uuid4().hex[:8]}@example.test", "displayName": "Skills"},
    )
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    session = redeemed.cookies["sf_session"]
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
    attempt_id = started.json()["attemptId"]
    view = client.get(f"/api/v1/attempts/{attempt_id}").json()
    answers = {"sql": "a", "python": "b"}
    for item in view["items"]:
        saved = client.put(
            f"/api/v1/attempts/{attempt_id}/items/{item['id']}/draft",
            json={"draft": {"optionId": answers[item["title"]]}, "draftVersion": item["draftVersion"]},
        )
        assert saved.status_code == 200, saved.text
    assert client.post(f"/api/v1/attempts/{attempt_id}:submit").status_code == 200
    drain_evaluations()
    return attempt_id, session


def _submitted_rubric(client: TestClient, email: str) -> tuple[str, str]:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"comment-{uuid4().hex[:8]}",
            "type": "scenario",
            "title": "Incident write-up",
            "instructionsMarkdown": "Describe the failure.",
            "skills": ["debugging"],
            "criteria": [
                {"key": "clarity", "name": "Clarity", "weight": "2", "maxScore": "5"},
                {"key": "depth", "name": "Depth", "weight": "3", "maxScore": "5"},
            ],
        },
    )
    assert created.status_code == 200, created.text
    version_id = created.json()["versionId"]
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Write-up", "durationSeconds": 1800, **_window()},
    )
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event.json()["eventId"], "email": email, "displayName": "Candidate"},
    )
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    session = redeemed.cookies["sf_session"]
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
    return attempt_id, session


def test_published_skill_listings_are_descriptive_and_not_a_rank(client: TestClient) -> None:
    attempt_id, candidate_session = _submitted_skill_attempt(client)
    login(client, "recruiter@acme.test")
    published = client.post(f"/api/v1/attempts/{attempt_id}/report:publish")
    assert published.status_code == 200, published.text
    snapshot = published.json()["snapshot"]
    assert [row["skillKey"] for row in snapshot["strengths"]] == ["sql"]
    assert [row["skillKey"] for row in snapshot["weaknesses"]] == ["python"]
    assert "descriptive" in snapshot["skillListing"]
    assert "hiring rank" in snapshot["skillListing"]
    assert "rank" not in snapshot
    assert "shortlist" not in snapshot
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    client.cookies.set("sf_session", candidate_session)
    own = client.get(f"/api/v1/attempts/{attempt_id}/report")
    assert own.status_code == 200, own.text
    assert own.json()["snapshot"]["strengths"][0]["skillKey"] == "sql"


def test_publish_includes_chosen_comments_and_keeps_the_rest_on_the_scoring_screen(client: TestClient) -> None:
    attempt_id, candidate_session = _submitted_rubric(client, "comments@example.test")
    login(client, "interviewer@acme.test")
    item_id = client.get(f"/api/v1/attempts/{attempt_id}").json()["items"][0]["id"]
    listed = client.get(f"/api/v1/attempts/{attempt_id}/items/{item_id}/evaluations").json()
    criteria = {row["key"]: row for row in listed["criteria"]}
    clarity = client.post(
        "/api/v1/manual-reviews",
        json={
            "attemptId": attempt_id,
            "itemId": item_id,
            "criterionId": criteria["clarity"]["id"],
            "score": "4",
            "comments": "Clear write-up.",
        },
    )
    depth = client.post(
        "/api/v1/manual-reviews",
        json={
            "attemptId": attempt_id,
            "itemId": item_id,
            "criterionId": criteria["depth"]["id"],
            "score": "2",
            "comments": "Missed the rollback.",
        },
    )
    assert clarity.status_code == 200, clarity.text
    assert depth.status_code == 200, depth.text
    draft = client.get(f"/api/v1/attempts/{attempt_id}/report")
    assert draft.status_code == 200, draft.text
    assert draft.json()["state"] == "draft"
    assert draft.json()["snapshot"]["comments"] == []
    scoring = client.get(f"/api/v1/attempts/{attempt_id}/items/{item_id}/evaluations")
    assert "Clear write-up." in scoring.text
    assert "Missed the rollback." in scoring.text

    login(client, "recruiter@acme.test")
    unknown = client.post(
        f"/api/v1/attempts/{attempt_id}/report:publish",
        json={"includedReviewIds": [str(uuid4())]},
    )
    assert unknown.status_code == 422
    published = client.post(
        f"/api/v1/attempts/{attempt_id}/report:publish",
        json={"includedReviewIds": [clarity.json()["reviewId"]]},
    )
    assert published.status_code == 200, published.text
    snapshot = published.json()["snapshot"]
    assert [row["comments"] for row in snapshot["comments"]] == ["Clear write-up."]
    assert "Missed the rollback." not in published.text
    csv_body = client.get(f"/api/v1/attempts/{attempt_id}/report.csv")
    assert csv_body.status_code == 200, csv_body.text
    assert "Clear write-up." in csv_body.text
    assert "Missed the rollback." not in csv_body.text
    scoring = client.get(f"/api/v1/attempts/{attempt_id}/items/{item_id}/evaluations")
    assert scoring.status_code == 200, scoring.text
    assert "Missed the rollback." in scoring.text

    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    client.cookies.set("sf_session", candidate_session)
    own = client.get(f"/api/v1/attempts/{attempt_id}/report")
    assert own.status_code == 200, own.text
    assert "Clear write-up." in own.text
    assert "Missed the rollback." not in own.text
    own_csv = client.get(f"/api/v1/attempts/{attempt_id}/report.csv")
    assert "Clear write-up." in own_csv.text
    assert "Missed the rollback." not in own_csv.text


def test_cross_tenant_report_publish_returns_404(client: TestClient) -> None:
    attempt_id, _session = _submitted_skill_attempt(client)
    globex = join_organization("recruiter@acme.test", "globex", "recruiter")
    login(client, "recruiter@acme.test")
    assert client.post("/api/v1/me/organization", json={"organizationId": globex}).status_code == 200
    hidden = client.get(f"/api/v1/attempts/{attempt_id}/report")
    assert hidden.status_code == 404
    published = client.post(f"/api/v1/attempts/{attempt_id}/report:publish", json={"includedReviewIds": []})
    assert published.status_code == 404

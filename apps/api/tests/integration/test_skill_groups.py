"""Published reports group criterion scores by challenge skills and omit any rank."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from tests.helpers import drain_evaluations, login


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
    version_id = created.json()["versionId"]
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    return version_id


def test_report_groups_criterion_scores_by_skill_without_a_rank(client: TestClient) -> None:
    sql_version = _publish_choice(client, f"skill-sql-{uuid4().hex[:8]}", "sql")
    python_version = _publish_choice(client, f"skill-py-{uuid4().hex[:8]}", "python")
    login(client, "recruiter@acme.test")
    template = client.post(
        "/api/v1/assessments",
        json={"title": "Skill screen", "durationSeconds": 1800, "randomizeOrder": False},
    )
    assessment_id = template.json()["id"]
    for version_id in (sql_version, python_version):
        added = client.post(
            f"/api/v1/assessments/{assessment_id}/items",
            json={"challengeVersionId": version_id, "weight": 1},
        )
        assert added.status_code == 200, added.text
    event = client.post("/api/v1/events", json={"assessmentId": assessment_id, "title": "Skill screen", **_window()})
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event.json()["eventId"], "email": "skills@example.test", "displayName": "Skills"},
    )
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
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
    login(client, "recruiter@acme.test")
    published = client.post(f"/api/v1/attempts/{attempt_id}/report:publish")
    assert published.status_code == 200, published.text
    report = client.get(f"/api/v1/attempts/{attempt_id}/report")
    assert report.status_code == 200, report.text
    snapshot = report.json()["snapshot"]
    groups = {row["skillKey"]: row for row in snapshot["skillGroups"]}
    assert set(groups) == {"sql", "python"}
    assert groups["sql"]["score"] == 1.0
    assert groups["sql"]["maxScore"] == 1.0
    assert groups["python"]["score"] == 0.0
    assert groups["python"]["maxScore"] == 1.0
    assert "rank" not in snapshot
    assert "shortlist" not in snapshot
    assert "correctOptionIds" not in report.text
    for group in snapshot["skillGroups"]:
        assert "rank" not in group

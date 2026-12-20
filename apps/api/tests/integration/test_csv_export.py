"""Published report CSV columns match the snapshot figures and omit solutions."""

import csv
import io
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from tests.helpers import drain_evaluations, login

CSV_COLUMNS = [
    "attemptId",
    "scoreTotal",
    "scoreMax",
    "itemId",
    "itemScore",
    "criterionKey",
    "score",
    "maxScore",
    "skills",
    "comments",
]
SOLUTION_MARKERS = ("correctOptionIds", "hiddenTests", "solution", "answerKey")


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


def _submitted_skill_attempt(client: TestClient) -> tuple[str, str]:
    sql_version = _publish_choice(client, f"csv-sql-{uuid4().hex[:8]}", "sql")
    python_version = _publish_choice(client, f"csv-py-{uuid4().hex[:8]}", "python")
    login(client, "recruiter@acme.test")
    template = client.post(
        "/api/v1/assessments",
        json={"title": "CSV screen", "durationSeconds": 1800, "randomizeOrder": False},
    )
    assessment_id = template.json()["id"]
    for version_id in (sql_version, python_version):
        added = client.post(
            f"/api/v1/assessments/{assessment_id}/items",
            json={"challengeVersionId": version_id, "weight": 1},
        )
        assert added.status_code == 200, added.text
    event = client.post("/api/v1/events", json={"assessmentId": assessment_id, "title": "CSV screen", **_window()})
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event.json()["eventId"], "email": f"csv-{uuid4().hex[:8]}@example.test", "displayName": "CSV"},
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


def test_csv_columns_match_published_figures_and_omit_solutions(client: TestClient) -> None:
    attempt_id, candidate_session = _submitted_skill_attempt(client)
    login(client, "recruiter@acme.test")
    draft_csv = client.get(f"/api/v1/attempts/{attempt_id}/report.csv")
    assert draft_csv.status_code == 404
    published = client.post(f"/api/v1/attempts/{attempt_id}/report:publish")
    assert published.status_code == 200, published.text
    report = client.get(f"/api/v1/attempts/{attempt_id}/report")
    assert report.status_code == 200, report.text
    snapshot = report.json()["snapshot"]
    exported = client.get(f"/api/v1/attempts/{attempt_id}/report.csv")
    assert exported.status_code == 200, exported.text
    assert exported.headers["content-type"].startswith("text/csv")
    reader = csv.DictReader(io.StringIO(exported.text))
    assert reader.fieldnames == CSV_COLUMNS
    rows = list(reader)
    expected = []
    for item in snapshot["items"]:
        for criterion in item["criteria"]:
            expected.append(
                {
                    "attemptId": attempt_id,
                    "scoreTotal": str(snapshot["scoreTotal"]),
                    "scoreMax": str(snapshot["scoreMax"]),
                    "itemId": item["itemId"],
                    "itemScore": str(item["score"]),
                    "criterionKey": criterion["criterionKey"],
                    "score": str(criterion["score"]),
                    "maxScore": str(criterion["maxScore"]),
                    "skills": ";".join(criterion["skills"]),
                    "comments": "",
                }
            )
    assert rows == expected
    reconstructed: dict[str, dict[str, float]] = {}
    for row in rows:
        for skill in filter(None, row["skills"].split(";")):
            group = reconstructed.setdefault(skill, {"score": 0.0, "maxScore": 0.0})
            group["score"] += float(row["score"])
            group["maxScore"] += float(row["maxScore"])
    published_groups = {group["skillKey"]: group for group in snapshot["skillGroups"]}
    assert set(reconstructed) == set(published_groups)
    for skill, group in published_groups.items():
        assert reconstructed[skill]["score"] == group["score"]
        assert reconstructed[skill]["maxScore"] == group["maxScore"]
    for marker in SOLUTION_MARKERS:
        assert marker not in exported.text
        assert marker not in (reader.fieldnames or [])

    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    client.cookies.set("sf_session", candidate_session)
    own = client.get(f"/api/v1/attempts/{attempt_id}/report.csv")
    assert own.status_code == 200, own.text
    assert own.text == exported.text


def test_candidate_cannot_export_another_candidates_csv(client: TestClient) -> None:
    first_attempt, first_session = _submitted_skill_attempt(client)
    second_attempt, _second_session = _submitted_skill_attempt(client)
    login(client, "recruiter@acme.test")
    assert client.post(f"/api/v1/attempts/{first_attempt}/report:publish").status_code == 200
    assert client.post(f"/api/v1/attempts/{second_attempt}/report:publish").status_code == 200
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    client.cookies.set("sf_session", first_session)
    foreign = client.get(f"/api/v1/attempts/{second_attempt}/report.csv")
    assert foreign.status_code == 404

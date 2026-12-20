from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import drain_evaluations, join_organization, login

from skillforge.db import get_migration_engine

OPTIONS = [
    {"id": "a", "markdown": "A"},
    {"id": "b", "markdown": "B"},
    {"id": "c", "markdown": "C"},
]


def _window() -> dict[str, str]:
    now = datetime.now(UTC)
    return {
        "windowStart": (now - timedelta(minutes=5)).isoformat(),
        "windowEnd": (now + timedelta(hours=2)).isoformat(),
    }


def test_proportional_scoring_and_extra_penalty_persist_and_stay_off_candidate_views(client: TestClient) -> None:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": "multi-score-mode",
            "type": "multiple_choice",
            "title": "Indexes",
            "instructionsMarkdown": "Choose both.",
            "options": OPTIONS,
            "correctOptionIds": ["a", "b"],
            "scoring": "proportional",
            "penalizeExtra": True,
        },
    )
    assert created.status_code == 200, created.text
    version_id = created.json()["versionId"]
    author_view = client.get(f"/api/v1/challenge-versions/{version_id}")
    assert author_view.status_code == 200, author_view.text
    assert author_view.json()["configuration"]["scoring"] == "proportional"
    assert author_view.json()["configuration"]["penalizeExtra"] is True
    preview = client.get(f"/api/v1/challenge-versions/{version_id}:preview")
    assert preview.status_code == 200, preview.text
    assert "correctOptionIds" not in preview.json()
    assert "penalizeExtra" not in preview.text
    login(client, "recruiter@acme.test")
    public = client.get(f"/api/v1/challenge-versions/{version_id}")
    assert public.status_code == 200
    assert "correctOptionIds" not in public.text
    assert "configuration" not in public.json()
    login(client, "author@acme.test")
    patched = client.patch(
        f"/api/v1/challenge-versions/{version_id}",
        json={"version": 1, "scoring": "all_or_nothing", "penalizeExtra": False},
    )
    assert patched.status_code == 200, patched.text
    stored = client.get(f"/api/v1/challenge-versions/{version_id}").json()["configuration"]
    assert stored["scoring"] == "all_or_nothing"
    assert stored["penalizeExtra"] is False
    restored = client.patch(
        f"/api/v1/challenge-versions/{version_id}",
        json={"version": 2, "scoring": "proportional", "penalizeExtra": True},
    )
    assert restored.status_code == 200, restored.text
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    current = client.get(f"/api/v1/challenge-versions/{version_id}")
    published = client.patch(
        f"/api/v1/challenge-versions/{version_id}",
        json={"version": current.json()["version"], "scoring": "all_or_nothing"},
    )
    assert published.status_code == 409, published.text
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={
            "challengeVersionId": version_id,
            "title": "Indexes",
            "durationSeconds": 1800,
            **_window(),
        },
    )
    invited = client.post("/api/v1/invitations", json={"eventId": event.json()["eventId"], "email": "multi-score@example.test"})
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
    view = client.get(f"/api/v1/attempts/{started.json()['attemptId']}")
    assert view.status_code == 200, view.text
    assert "correctOptionIds" not in view.text
    item_id = view.json()["items"][0]["id"]
    saved = client.put(
        f"/api/v1/attempts/{started.json()['attemptId']}/items/{item_id}/draft",
        json={"draft": {"optionIds": ["a", "c"]}, "draftVersion": 1},
    )
    assert saved.status_code == 200, saved.text
    assert client.post(f"/api/v1/attempts/{started.json()['attemptId']}:submit").status_code == 200
    drain_evaluations()
    login(client, "interviewer@acme.test")
    listed = client.get(f"/api/v1/attempts/{started.json()['attemptId']}/items/{item_id}/evaluations")
    assert listed.status_code == 200, listed.text
    assert listed.json()["evaluations"][0]["score"] == 0.0
    assert listed.json()["evaluations"][0]["evidence"]["scoring"] == "proportional"
    assert "correctOptionIds" not in listed.text
    with get_migration_engine().begin() as connection:
        configuration = connection.execute(
            text("SELECT configuration FROM evaluation_criteria WHERE challenge_version_id = :id"),
            {"id": version_id},
        ).scalar_one()
    assert configuration["scoring"] == "proportional"
    assert configuration["penalizeExtra"] is True


def test_unknown_or_foreign_scoring_is_rejected(client: TestClient) -> None:
    login(client, "author@acme.test")
    unknown = client.post(
        "/api/v1/challenges",
        json={
            "slug": "multi-score-unknown",
            "type": "multiple_choice",
            "title": "Indexes",
            "instructionsMarkdown": "Choose both.",
            "options": OPTIONS,
            "correctOptionIds": ["a", "b"],
            "scoring": "ranked",
        },
    )
    assert unknown.status_code == 422, unknown.text
    single = client.post(
        "/api/v1/challenges",
        json={
            "slug": "single-score-partial",
            "type": "single_choice",
            "title": "Primary key",
            "instructionsMarkdown": "Choose one.",
            "options": OPTIONS,
            "correctOptionIds": ["a"],
            "scoring": "proportional",
        },
    )
    assert single.status_code == 422, single.text
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": "multi-score-foreign",
            "type": "multiple_choice",
            "title": "Indexes",
            "instructionsMarkdown": "Choose both.",
            "options": OPTIONS,
            "correctOptionIds": ["a", "b"],
        },
    )
    assert created.status_code == 200, created.text
    version_id = created.json()["versionId"]
    login(client, "recruiter@acme.test")
    assert (
        client.patch(
            f"/api/v1/challenge-versions/{version_id}",
            json={"version": 1, "scoring": "proportional"},
        ).status_code
        == 403
    )
    globex = join_organization("author@acme.test", "globex", "challenge_author")
    login(client, "author@acme.test")
    assert client.post("/api/v1/me/organization", json={"organizationId": globex}).status_code == 200
    assert client.get(f"/api/v1/challenge-versions/{version_id}").status_code == 404
    assert (
        client.patch(
            f"/api/v1/challenge-versions/{version_id}",
            json={"version": 1, "scoring": "proportional"},
        ).status_code
        == 404
    )

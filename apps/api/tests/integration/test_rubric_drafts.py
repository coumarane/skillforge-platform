from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import join_organization, login

from skillforge.db import get_migration_engine

SENTINEL = "CONFIDENTIAL-AUTHOR-NOTE-DO-NOT-LEAK"


def test_scenario_rubric_weights_persist_and_notes_stay_off_the_candidate_view(client: TestClient) -> None:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": "scenario-rubric",
            "type": "scenario",
            "title": "Incident write-up",
            "instructionsMarkdown": "Describe the failure.",
            "criteria": [
                {"key": "clarity", "name": "Clarity", "weight": "2", "maxScore": "5", "notes": SENTINEL},
                {"key": "depth", "name": "Depth", "weight": "3", "maxScore": "5", "notes": "Look for trade-offs."},
            ],
            "authorNotes": SENTINEL,
        },
    )
    assert created.status_code == 200, created.text
    version_id = created.json()["versionId"]
    author_view = client.get(f"/api/v1/challenge-versions/{version_id}")
    assert author_view.status_code == 200, author_view.text
    criteria = {row["key"]: row for row in author_view.json()["criteria"]}
    assert criteria["clarity"]["weight"] == 2
    assert criteria["depth"]["weight"] == 3
    assert criteria["clarity"]["notes"] == SENTINEL
    assert author_view.json()["configuration"]["authorNotes"] == SENTINEL
    login(client, "recruiter@acme.test")
    public = client.get(f"/api/v1/challenge-versions/{version_id}")
    assert public.status_code == 200
    assert SENTINEL not in public.text
    assert "criteria" not in public.json()
    login(client, "author@acme.test")
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    login(client, "recruiter@acme.test")
    now = datetime.now(UTC)
    event = client.post(
        "/api/v1/events",
        json={
            "challengeVersionId": version_id,
            "title": "Write-up",
            "durationSeconds": 1800,
            "windowStart": (now - timedelta(minutes=5)).isoformat(),
            "windowEnd": (now + timedelta(hours=2)).isoformat(),
        },
    )
    invited = client.post("/api/v1/invitations", json={"eventId": event.json()["eventId"], "email": "rubric@example.test"})
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
    view = client.get(f"/api/v1/attempts/{started.json()['attemptId']}")
    assert view.status_code == 200, view.text
    assert SENTINEL not in view.text
    with get_migration_engine().begin() as connection:
        weights = connection.execute(
            text("SELECT key, weight FROM evaluation_criteria WHERE challenge_version_id = :id ORDER BY key"),
            {"id": version_id},
        ).all()
    assert [(row[0], float(row[1])) for row in weights] == [("clarity", 2.0), ("depth", 3.0)]


def test_draft_rubric_patch_stays_off_candidate_views_and_rejects_published_or_foreign_ids(client: TestClient) -> None:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": "scenario-rubric-patch",
            "type": "scenario",
            "title": "Incident write-up",
            "instructionsMarkdown": "Describe the failure.",
            "criteria": [{"key": "clarity", "name": "Clarity", "weight": "1", "maxScore": "5"}],
        },
    )
    assert created.status_code == 200, created.text
    version_id = created.json()["versionId"]
    patched = client.patch(
        f"/api/v1/challenge-versions/{version_id}",
        json={
            "version": 1,
            "criteria": [
                {"key": "clarity", "name": "Clarity", "weight": "2", "maxScore": "5", "notes": SENTINEL},
                {"key": "depth", "name": "Depth", "weight": "3", "maxScore": "5", "notes": "Look for trade-offs."},
            ],
            "authorNotes": SENTINEL,
        },
    )
    assert patched.status_code == 200, patched.text
    author_view = client.get(f"/api/v1/challenge-versions/{version_id}")
    criteria = {row["key"]: row for row in author_view.json()["criteria"]}
    assert criteria["clarity"]["weight"] == 2
    assert criteria["depth"]["weight"] == 3
    assert criteria["clarity"]["notes"] == SENTINEL
    assert author_view.json()["configuration"]["authorNotes"] == SENTINEL
    preview = client.get(f"/api/v1/challenge-versions/{version_id}:preview")
    assert preview.status_code == 200, preview.text
    assert SENTINEL not in preview.text
    assert "criteria" not in preview.json()
    login(client, "recruiter@acme.test")
    public = client.get(f"/api/v1/challenge-versions/{version_id}")
    assert public.status_code == 200
    assert SENTINEL not in public.text
    assert "criteria" not in public.json()
    assert client.patch(f"/api/v1/challenge-versions/{version_id}", json={"version": 2, "authorNotes": "no"}).status_code == 403
    login(client, "author@acme.test")
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    current = client.get(f"/api/v1/challenge-versions/{version_id}")
    published = client.patch(
        f"/api/v1/challenge-versions/{version_id}",
        json={
            "version": current.json()["version"],
            "criteria": [{"key": "clarity", "name": "Clarity", "weight": "1", "maxScore": "5"}],
        },
    )
    assert published.status_code == 409, published.text
    globex = join_organization("author@acme.test", "globex", "challenge_author")
    login(client, "author@acme.test")
    assert client.post("/api/v1/me/organization", json={"organizationId": globex}).status_code == 200
    assert client.get(f"/api/v1/challenge-versions/{version_id}").status_code == 404
    assert (
        client.patch(
            f"/api/v1/challenge-versions/{version_id}",
            json={"version": current.json()["version"], "authorNotes": "foreign"},
        ).status_code
        == 404
    )

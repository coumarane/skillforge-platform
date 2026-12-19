"""Candidate deletion is asynchronous, idempotent, and skipped under legal hold."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import drain_deletions, join_organization, login

from skillforge.candidates.deletion import sweep_retention
from skillforge.db import get_migration_engine

FORBIDDEN = "urn:skillforge:problem:forbidden"


def _window() -> dict[str, str]:
    now = datetime.now(UTC)
    return {
        "windowStart": (now - timedelta(minutes=5)).isoformat(),
        "windowEnd": (now + timedelta(hours=2)).isoformat(),
    }


def _invite(client: TestClient, email: str) -> str:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"delete-{uuid4().hex[:8]}",
            "type": "single_choice",
            "title": "Delete",
            "options": [{"id": "a", "markdown": "a"}, {"id": "b", "markdown": "b"}],
            "correctOptionIds": ["a"],
        },
    )
    version_id = created.json()["versionId"]
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Delete", "durationSeconds": 1800, **_window()},
    )
    invited = client.post("/api/v1/invitations", json={"eventId": event.json()["eventId"], "email": email, "displayName": "Delete"})
    assert invited.status_code == 200, invited.text
    with get_migration_engine().begin() as connection:
        candidate_id = connection.execute(
            text("SELECT candidate_id FROM assignments WHERE id = :id"),
            {"id": invited.json()["assignmentId"]},
        ).scalar_one()
    return str(candidate_id)


def _emails(client: TestClient, email: str) -> list[str]:
    listed = client.get("/api/v1/candidates", params={"email": email})
    assert listed.status_code == 200, listed.text
    return [row["email"] for row in listed.json()["data"]]


def test_admin_deletion_is_idempotent_and_hides_the_email(client: TestClient) -> None:
    email = f"erase-{uuid4().hex[:8]}@example.test"
    neighbor_email = f"keep-{uuid4().hex[:8]}@example.test"
    candidate_id = _invite(client, email)
    neighbor_id = _invite(client, neighbor_email)
    login(client, "recruiter@acme.test")
    assert client.post(f"/api/v1/candidates/{candidate_id}:delete").status_code == 403
    login(client, "admin@acme.test")
    assert email in _emails(client, email)
    requested = client.post(f"/api/v1/candidates/{candidate_id}:delete")
    assert requested.status_code == 202, requested.text
    assert requested.json()["status"] == "deletion_pending"
    assert drain_deletions() == 1
    assert _emails(client, email) == []
    assert client.get(f"/api/v1/candidates/{candidate_id}").status_code == 404
    assert neighbor_email in _emails(client, neighbor_email)
    assert client.get(f"/api/v1/candidates/{neighbor_id}").status_code == 200
    second = client.post(f"/api/v1/candidates/{candidate_id}:delete")
    assert second.status_code == 200, second.text
    assert second.json() == {"candidateId": candidate_id, "status": "deleted"}
    assert drain_deletions() == 0
    with get_migration_engine().begin() as connection:
        row = (
            connection.execute(
                text("SELECT email, display_name, status FROM candidates WHERE id = :id"),
                {"id": candidate_id},
            )
            .mappings()
            .one()
        )
        neighbor = (
            connection.execute(
                text("SELECT email, status FROM candidates WHERE id = :id"),
                {"id": neighbor_id},
            )
            .mappings()
            .one()
        )
        erasures = connection.execute(
            text("SELECT count(*) FROM erasure_events WHERE subject_id = :id"),
            {"id": candidate_id},
        ).scalar_one()
        events = (
            connection.execute(
                text(
                    """
                SELECT action, metadata::text AS metadata, resource_id
                FROM audit_events
                WHERE action = 'candidate.erased' AND resource_id = :id
                """
                ),
                {"id": candidate_id},
            )
            .mappings()
            .all()
        )
    assert row["email"] is None
    assert row["display_name"] is None
    assert row["status"] == "deleted"
    assert neighbor["email"] == neighbor_email
    assert neighbor["status"] != "deleted"
    assert erasures == 1
    assert len(events) == 1
    assert email not in events[0]["metadata"]
    assert events[0]["resource_id"] == candidate_id


def test_legal_hold_skips_deletion_and_retention(client: TestClient) -> None:
    email = f"held-{uuid4().hex[:8]}@example.test"
    candidate_id = _invite(client, email)
    login(client, "admin@acme.test")
    assert client.post(f"/api/v1/candidates/{candidate_id}:hold").status_code == 200
    blocked = client.post(f"/api/v1/candidates/{candidate_id}:delete")
    assert blocked.status_code == 409
    with get_migration_engine().begin() as connection:
        connection.execute(
            text("UPDATE candidates SET retention_delete_at = now() - interval '1 day' WHERE id = :id"),
            {"id": candidate_id},
        )
    assert sweep_retention() == 0
    assert drain_deletions() == 0
    assert email in _emails(client, email)
    assert client.post(f"/api/v1/candidates/{candidate_id}:release-hold").status_code == 200
    assert sweep_retention() == 1
    assert drain_deletions() == 1
    assert _emails(client, email) == []


def test_cross_tenant_delete_returns_404(client: TestClient) -> None:
    candidate_id = _invite(client, f"foreign-{uuid4().hex[:8]}@example.test")
    join_organization("admin@acme.test", "globex", "organization_administrator")
    login(client, "admin@acme.test")
    globex = None
    with get_migration_engine().begin() as connection:
        globex = str(connection.execute(text("SELECT id FROM organizations WHERE slug = 'globex'")).scalar_one())
    assert client.post("/api/v1/me/organization", json={"organizationId": globex}).status_code == 200
    hidden = client.post(f"/api/v1/candidates/{candidate_id}:delete")
    assert hidden.status_code == 404
    with get_migration_engine().begin() as connection:
        status = connection.execute(text("SELECT status FROM candidates WHERE id = :id"), {"id": candidate_id}).scalar_one()
    assert status != "deleted"
    assert status != "deletion_pending"

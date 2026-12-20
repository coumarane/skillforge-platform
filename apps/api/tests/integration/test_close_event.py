from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import join_organization, login

from skillforge.db import get_migration_engine


def _window() -> dict[str, str]:
    now = datetime.now(UTC)
    return {
        "windowStart": (now - timedelta(minutes=5)).isoformat(),
        "windowEnd": (now + timedelta(hours=2)).isoformat(),
    }


def _publish_choice(client: TestClient) -> str:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"close-{uuid4().hex[:8]}",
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


def _open_event(client: TestClient, version_id: str | None = None) -> str:
    version_id = version_id or _publish_choice(client)
    login(client, "recruiter@acme.test")
    event = client.post(
        "/api/v1/events",
        json={"challengeVersionId": version_id, "title": "Close", "durationSeconds": 1800, **_window()},
    )
    assert event.status_code == 200, event.text
    return event.json()["eventId"]


def _set_retention_period(days: int | None) -> None:
    with get_migration_engine().begin() as connection:
        connection.execute(text("UPDATE organizations SET retention_days = :days WHERE slug = 'acme'"), {"days": days})


def test_close_without_a_retention_period_sets_no_deletion_date(client: TestClient) -> None:
    event_id = _open_event(client)
    invited = client.post("/api/v1/invitations", json={"eventId": event_id, "email": f"nodate-{uuid4().hex[:8]}@example.test"})
    assert invited.status_code == 200, invited.text
    assert client.post(f"/api/v1/events/{event_id}:close").status_code == 200
    with get_migration_engine().begin() as connection:
        date = connection.execute(text("SELECT retention_delete_at FROM candidates WHERE id = :id"), {"id": UUID(invited.json()["candidateId"])}).scalar_one()
    assert date is None


def test_close_starts_retention_and_blocks_new_work(client: TestClient) -> None:
    _set_retention_period(30)
    event_id = _open_event(client)
    email = f"close-{uuid4().hex[:8]}@example.test"
    invited = client.post("/api/v1/invitations", json={"eventId": event_id, "email": email, "displayName": "Close"})
    assert invited.status_code == 200, invited.text
    candidate_id = invited.json()["candidateId"]
    closed = client.post(f"/api/v1/events/{event_id}:close")
    assert closed.status_code == 200, closed.text
    assert closed.json()["status"] == "closed"
    blocked_invite = client.post(
        "/api/v1/invitations",
        json={"eventId": event_id, "email": f"late-{uuid4().hex[:8]}@example.test", "displayName": "Late"},
    )
    assert blocked_invite.status_code == 409, blocked_invite.text
    reschedule = client.post(
        f"/api/v1/events/{event_id}:reschedule",
        json=_window(),
    )
    assert reschedule.status_code == 409, reschedule.text
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    if redeemed.status_code == 200:
        client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
        started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
        assert started.status_code == 409, started.text
    with get_migration_engine().begin() as connection:
        row = (
            connection.execute(
                text("SELECT email, status, retention_delete_at FROM candidates WHERE id = :id"),
                {"id": UUID(candidate_id)},
            )
            .mappings()
            .one()
        )
        audit = connection.execute(
            text("SELECT action FROM audit_events WHERE resource_id = :id AND action = 'assessment.close'"),
            {"id": event_id},
        ).scalar_one()
        organization = connection.execute(text("SELECT retention_days FROM organizations WHERE slug = 'acme'")).scalar_one()
    assert row["email"] == email
    assert row["status"] != "deleted"
    assert row["retention_delete_at"] is not None
    assert row["retention_delete_at"] > datetime.now(UTC) + timedelta(days=int(organization) - 1)
    assert audit == "assessment.close"
    login(client, "recruiter@acme.test")
    again = client.post(f"/api/v1/events/{event_id}:close")
    assert again.status_code == 200, again.text
    assert again.json()["status"] == "closed"


def test_close_keeps_the_later_retention_date_when_another_event_is_open(client: TestClient) -> None:
    _set_retention_period(30)
    version_id = _publish_choice(client)
    first = _open_event(client, version_id)
    email = f"later-{uuid4().hex[:8]}@example.test"
    invited = client.post("/api/v1/invitations", json={"eventId": first, "email": email, "displayName": "Later"})
    assert invited.status_code == 200, invited.text
    candidate_id = invited.json()["candidateId"]
    second = _open_event(client, version_id)
    second_invite = client.post("/api/v1/invitations", json={"eventId": second, "email": email, "displayName": "Later"})
    assert second_invite.status_code == 200, second_invite.text
    closed = client.post(f"/api/v1/events/{first}:close")
    assert closed.status_code == 200, closed.text
    with get_migration_engine().begin() as connection:
        first_date = connection.execute(
            text("SELECT retention_delete_at FROM candidates WHERE id = :id"),
            {"id": UUID(candidate_id)},
        ).scalar_one()
    assert first_date is None
    later = datetime.now(UTC) + timedelta(days=400)
    with get_migration_engine().begin() as connection:
        connection.execute(
            text("UPDATE candidates SET retention_delete_at = :when WHERE id = :id"),
            {"when": later, "id": UUID(candidate_id)},
        )
    login(client, "recruiter@acme.test")
    closed_second = client.post(f"/api/v1/events/{second}:close")
    assert closed_second.status_code == 200, closed_second.text
    with get_migration_engine().begin() as connection:
        kept = connection.execute(
            text("SELECT retention_delete_at FROM candidates WHERE id = :id"),
            {"id": UUID(candidate_id)},
        ).scalar_one()
    assert kept == later


def test_close_hides_a_foreign_event(client: TestClient) -> None:
    event_id = _open_event(client)
    join_organization("recruiter@acme.test", "globex", "recruiter")
    login(client, "recruiter@acme.test")
    globex = None
    with get_migration_engine().begin() as connection:
        globex = connection.execute(text("SELECT id FROM organizations WHERE slug = 'globex'")).scalar_one()
    assert client.post("/api/v1/me/organization", json={"organizationId": str(globex)}).status_code == 200
    hidden = client.post(f"/api/v1/events/{event_id}:close")
    assert hidden.status_code == 404, hidden.text

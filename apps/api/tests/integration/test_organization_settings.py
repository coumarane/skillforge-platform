"""Organization settings, retention default, and candidate legal hold."""

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import drain_deletions, join_organization, login

from skillforge.db import get_migration_engine

VALIDATION = "urn:skillforge:problem:validation"
CONFLICT = "urn:skillforge:problem:conflict"
FORBIDDEN = "urn:skillforge:problem:forbidden"


def _organization_id(slug: str) -> str:
    with get_migration_engine().begin() as connection:
        return str(connection.execute(text("SELECT id FROM organizations WHERE slug = :slug"), {"slug": slug}).scalar_one())


def _window() -> dict[str, str]:
    now = datetime.now(UTC)
    return {"windowStart": (now - timedelta(minutes=5)).isoformat(), "windowEnd": (now + timedelta(hours=2)).isoformat()}


def _invite_candidate(client: TestClient, email: str) -> str:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"hold-{email.split('@')[0]}",
            "type": "single_choice",
            "title": "Hold",
            "options": [{"id": "a", "markdown": "a"}, {"id": "b", "markdown": "b"}],
            "correctOptionIds": ["a"],
        },
    )
    version_id = created.json()["versionId"]
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    login(client, "recruiter@acme.test")
    event = client.post("/api/v1/events", json={"challengeVersionId": version_id, "title": "Hold", "durationSeconds": 600, **_window()})
    invited = client.post("/api/v1/invitations", json={"eventId": event.json()["eventId"], "email": email, "displayName": "Held"})
    assert invited.status_code == 200, invited.text
    return invited.json()["candidateId"]


def test_a_new_organization_has_no_retention_period_and_no_automatic_deletion(client: TestClient) -> None:
    login(client, "admin@acme.test")
    organization_id = _organization_id("acme")
    response = client.get(f"/api/v1/organizations/{organization_id}")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["retentionDays"] is None
    assert body["retentionAutoDelete"] is False
    assert body["region"] == "local"
    assert body["invitationTtlHours"] is None
    assert body["privacyNoticeUrl"] == "https://example.test/privacy"
    assert body["lawfulBasisNote"] == ""
    assert body["version"] == 1


def test_settings_round_trip_through_get_and_patch(client: TestClient) -> None:
    login(client, "admin@acme.test")
    organization_id = _organization_id("acme")
    patched = client.patch(
        f"/api/v1/organizations/{organization_id}",
        json={
            "version": 1,
            "retentionDays": 90,
            "region": "local",
            "invitationTtlHours": 48,
            "quotas": {"members": 25, "activeAttempts": 10, "workspaceSlots": 0},
            "branding": {"accentColor": "#224466", "candidateFacingName": "Acme Hiring"},
        },
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["retentionDays"] == 90
    assert body["invitationTtlHours"] == 48
    assert body["quotas"] == {"members": 25, "activeAttempts": 10, "workspaceSlots": 0}
    assert body["branding"]["accentColor"] == "#224466"
    assert body["branding"]["candidateFacingName"] == "Acme Hiring"
    assert body["version"] == 2
    fetched = client.get(f"/api/v1/organizations/{organization_id}")
    assert fetched.json() == body


def _audit(action: str, organization_id: str) -> list[dict]:
    with get_migration_engine().begin() as connection:
        rows = connection.execute(
            text("SELECT metadata FROM audit_events WHERE action = :action AND organization_id = :org ORDER BY occurred_at, id"),
            {"action": action, "org": organization_id},
        )
        return [dict(row[0]) for row in rows]


def test_activating_automatic_deletion_needs_a_period_in_the_same_request(client: TestClient) -> None:
    login(client, "admin@acme.test")
    organization_id = _organization_id("acme")
    url = f"/api/v1/organizations/{organization_id}"
    refused = client.patch(url, json={"version": 1, "retentionAutoDelete": True})
    assert refused.status_code == 422, refused.text
    assert refused.json()["type"] == VALIDATION
    # A period stored earlier is not consent to delete after it.
    stored = client.patch(url, json={"version": 1, "retentionDays": 60})
    assert stored.status_code == 200, stored.text
    assert stored.json()["retentionAutoDelete"] is False
    still_refused = client.patch(url, json={"version": 2, "retentionAutoDelete": True})
    assert still_refused.status_code == 422
    activated = client.patch(url, json={"version": 2, "retentionAutoDelete": True, "retentionDays": 45})
    assert activated.status_code == 200, activated.text
    assert activated.json()["retentionDays"] == 45
    assert activated.json()["retentionAutoDelete"] is True
    cleared = client.patch(url, json={"version": 3, "retentionDays": None})
    assert cleared.status_code == 422
    deactivated = client.patch(url, json={"version": 3, "retentionAutoDelete": False})
    assert deactivated.status_code == 200, deactivated.text
    assert deactivated.json()["retentionAutoDelete"] is False
    assert _audit("organization.retention_changed", organization_id) == [
        {"autoDelete": False, "retentionDays": 60, "previousAutoDelete": False, "previousRetentionDays": None},
        {"autoDelete": True, "retentionDays": 45, "previousAutoDelete": False, "previousRetentionDays": 60},
        {"autoDelete": False, "retentionDays": 45, "previousAutoDelete": True, "previousRetentionDays": 45},
    ]


def test_only_a_retention_manager_can_activate_automatic_deletion(client: TestClient) -> None:
    organization_id = _organization_id("acme")
    login(client, "recruiter@acme.test")
    denied = client.patch(f"/api/v1/organizations/{organization_id}", json={"version": 1, "retentionAutoDelete": True, "retentionDays": 30})
    assert denied.status_code == 403
    with get_migration_engine().begin() as connection:
        active = connection.execute(text("SELECT retention_auto_delete FROM organizations WHERE id = :id"), {"id": organization_id}).scalar_one()
    assert active is False


def test_the_database_refuses_activation_without_a_period() -> None:
    import pytest
    from sqlalchemy.exc import IntegrityError

    with pytest.raises(IntegrityError), get_migration_engine().begin() as connection:
        connection.execute(text("UPDATE organizations SET retention_auto_delete = true, retention_days = NULL WHERE slug = 'acme'"))


def test_out_of_range_settings_are_422(client: TestClient) -> None:
    login(client, "admin@acme.test")
    organization_id = _organization_id("acme")
    for payload in (
        {"version": 1, "retentionDays": 0},
        {"version": 1, "retentionDays": 3651},
        {"version": 1, "invitationTtlHours": 0},
        {"version": 1, "branding": {"accentColor": "blue"}},
        {"version": 1, "branding": {"candidateFacingName": "<em>x</em>"}},
    ):
        response = client.patch(f"/api/v1/organizations/{organization_id}", json=payload)
        assert response.status_code == 422, payload
        assert response.json()["type"] == VALIDATION


def test_a_stale_version_is_409(client: TestClient) -> None:
    login(client, "admin@acme.test")
    organization_id = _organization_id("acme")
    first = client.patch(f"/api/v1/organizations/{organization_id}", json={"version": 1, "retentionDays": 200})
    assert first.status_code == 200, first.text
    stale = client.patch(f"/api/v1/organizations/{organization_id}", json={"version": 1, "retentionDays": 210})
    assert stale.status_code == 409
    assert stale.json()["type"] == CONFLICT
    assert client.get(f"/api/v1/organizations/{organization_id}").json()["retentionDays"] == 200


def test_a_recruiter_can_read_settings_and_cannot_patch_them(client: TestClient) -> None:
    organization_id = _organization_id("acme")
    login(client, "recruiter@acme.test")
    assert client.get(f"/api/v1/organizations/{organization_id}").status_code == 200
    denied = client.patch(f"/api/v1/organizations/{organization_id}", json={"version": 1, "retentionDays": 90})
    assert denied.status_code == 403
    assert denied.json()["type"] == FORBIDDEN


def test_cross_tenant_organization_and_candidate_ids_are_404(client: TestClient) -> None:
    candidate_id = _invite_candidate(client, "held@example.test")
    foreign = join_organization("author@acme.test", "globex", "challenge_author")
    login(client, "admin@acme.test")
    # Platform manage may read another organization's settings; PATCH stays on the active tenant.
    assert client.get(f"/api/v1/organizations/{foreign}").status_code == 200
    assert client.patch(f"/api/v1/organizations/{foreign}", json={"version": 1, "retentionDays": 30}).status_code == 404
    assert client.patch(f"/api/v1/organizations/{foreign}", json={"version": 1, "retentionAutoDelete": True, "retentionDays": 30}).status_code == 404
    login(client, "recruiter@acme.test")
    assert client.get(f"/api/v1/organizations/{foreign}").status_code == 404
    login(client, "admin@acme.test")
    assert client.post(f"/api/v1/candidates/{candidate_id}:hold").status_code == 200
    with get_migration_engine().begin() as connection:
        # Fabricate a candidate of the other tenant. Its notifications are tied to the original organization by a
        # composite key (issue #247), so they are detached first.
        connection.execute(text("UPDATE notifications SET candidate_id = NULL WHERE candidate_id = :id"), {"id": candidate_id})
        connection.execute(
            text("UPDATE candidates SET organization_id = :organization_id WHERE id = :id"),
            {"organization_id": foreign, "id": candidate_id},
        )
    hidden = client.post(f"/api/v1/candidates/{candidate_id}:hold")
    assert hidden.status_code == 404


def test_legal_hold_blocks_deletion_until_released(client: TestClient) -> None:
    candidate_id = _invite_candidate(client, "release@example.test")
    login(client, "admin@acme.test")
    held = client.post(f"/api/v1/candidates/{candidate_id}:hold")
    assert held.status_code == 200, held.text
    assert held.json() == {"candidateId": candidate_id, "legalHold": True}
    blocked = client.post(f"/api/v1/candidates/{candidate_id}:delete")
    assert blocked.status_code == 409
    with get_migration_engine().begin() as connection:
        row = (
            connection.execute(
                text("SELECT organization_id, legal_hold, status, email FROM candidates WHERE id = :id"),
                {"id": candidate_id},
            )
            .mappings()
            .one()
        )
    assert row["legal_hold"] is True
    assert row["status"] != "deleted"
    assert str(row["organization_id"]) == _organization_id("acme")
    released = client.post(f"/api/v1/candidates/{candidate_id}:release-hold")
    assert released.status_code == 200
    assert released.json()["legalHold"] is False
    deleted = client.post(f"/api/v1/candidates/{candidate_id}:delete")
    assert deleted.status_code == 202, deleted.text
    assert deleted.json()["status"] == "deletion_pending"
    assert drain_deletions() == 1


def test_recruiter_and_candidate_cannot_change_legal_hold(client: TestClient) -> None:
    candidate_id = _invite_candidate(client, "hold-scope@example.test")
    login(client, "recruiter@acme.test")
    assert client.post(f"/api/v1/candidates/{candidate_id}:hold").status_code == 403
    assert client.post(f"/api/v1/candidates/{candidate_id}:release-hold").status_code == 403
    login(client, "interviewer@acme.test")
    assert client.post(f"/api/v1/candidates/{candidate_id}:hold").status_code == 403
    assert client.post(f"/api/v1/candidates/{candidate_id}:release-hold").status_code == 403
    session = _candidate_session(client)
    assert session.post(f"/api/v1/candidates/{candidate_id}:hold").status_code in {403, 404}
    assert session.post(f"/api/v1/candidates/{candidate_id}:release-hold").status_code in {403, 404}


def test_a_candidate_session_cannot_read_organization_settings(client: TestClient) -> None:
    session = _candidate_session(client)
    assert session.get(f"/api/v1/organizations/{_organization_id('acme')}").status_code == 404


def _candidate_session(client: TestClient) -> TestClient:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": "settings-scope",
            "type": "single_choice",
            "title": "Scope",
            "options": [{"id": "a", "markdown": "a"}, {"id": "b", "markdown": "b"}],
            "correctOptionIds": ["a"],
        },
    )
    version_id = created.json()["versionId"]
    client.post(f"/api/v1/challenge-versions/{version_id}:publish")
    login(client, "recruiter@acme.test")
    event = client.post("/api/v1/events", json={"challengeVersionId": version_id, "title": "Scope", "durationSeconds": 600, **_window()})
    invited = client.post("/api/v1/invitations", json={"eventId": event.json()["eventId"], "email": "scope@example.test"})
    client.cookies.clear()
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    assert redeemed.status_code == 200, redeemed.text
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    return client


def test_the_invitation_states_a_retention_period_only_when_deletion_is_active(client: TestClient) -> None:
    def stated_period(email: str) -> object:
        with get_migration_engine().begin() as connection:
            payload = connection.execute(
                text("SELECT payload FROM outbox_messages WHERE event_type = 'notification.invitation' AND payload->>'recipient' = :email"),
                {"email": email},
            ).scalar_one()
        return payload.get("retentionDays")

    organization_id = _organization_id("acme")
    login(client, "admin@acme.test")
    assert client.patch(f"/api/v1/organizations/{organization_id}", json={"version": 1, "retentionDays": 60}).status_code == 200
    _invite_candidate(client, "inactive@example.test")
    assert stated_period("inactive@example.test") is None
    login(client, "admin@acme.test")
    activated = client.patch(f"/api/v1/organizations/{organization_id}", json={"version": 2, "retentionAutoDelete": True, "retentionDays": 45})
    assert activated.status_code == 200, activated.text
    _invite_candidate(client, "active@example.test")
    assert stated_period("active@example.test") == 45

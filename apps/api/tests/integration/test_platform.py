from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError, ProgrammingError
from tests.helpers import login

from skillforge.config import get_settings
from skillforge.db import get_migration_engine


def _publish_and_submit(client: TestClient) -> str:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": f"bg-{uuid4().hex[:8]}",
            "type": "single_choice",
            "title": "Primary key",
            "options": [{"id": "a", "markdown": "A"}, {"id": "b", "markdown": "B"}],
            "correctOptionIds": ["a"],
        },
    )
    version_id = created.json()["versionId"]
    client.post(f"/api/v1/challenge-versions/{version_id}:publish")
    login(client, "recruiter@acme.test")
    now = datetime.now(UTC)
    event = client.post(
        "/api/v1/events",
        json={
            "challengeVersionId": version_id,
            "title": "Screen",
            "durationSeconds": 1800,
            "windowStart": (now - timedelta(minutes=5)).isoformat(),
            "windowEnd": (now + timedelta(hours=2)).isoformat(),
        },
    )
    invited = client.post(
        "/api/v1/invitations",
        json={"eventId": event.json()["eventId"], "email": f"bg-{uuid4().hex[:8]}@example.test", "displayName": "Casey"},
    )
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": invited.json()["assignmentId"]})
    attempt_id = started.json()["attemptId"]
    view = client.get(f"/api/v1/attempts/{attempt_id}").json()
    item_id = view["items"][0]["id"]
    client.put(
        f"/api/v1/attempts/{attempt_id}/items/{item_id}/draft",
        json={"draft": {"optionId": "a"}, "draftVersion": view["items"][0]["draftVersion"]},
    )
    client.post(f"/api/v1/attempts/{attempt_id}:submit")
    return attempt_id


def test_platform_administrator_without_membership_can_sign_in_and_create_an_organization(client: TestClient) -> None:
    login(client, "platform@skillforge.test")
    me = client.get("/api/v1/me").json()
    assert me["memberships"] == []
    assert "platform.organizations.manage" in me["permissions"]
    assert "candidates.read" not in me["permissions"]
    created = client.post("/api/v1/organizations", json={"slug": f"org-{uuid4().hex[:8]}", "name": "New Org"})
    assert created.status_code == 201, created.text
    listed = client.get("/api/v1/organizations")
    assert listed.status_code == 200
    assert any(row["id"] == created.json()["id"] for row in listed.json()["data"])


def test_organization_administrator_cannot_create_an_organization_or_grant_platform_power(client: TestClient) -> None:
    login(client, "recruiter@acme.test")
    refused = client.post("/api/v1/organizations", json={"slug": "nope", "name": "Nope"})
    assert refused.status_code == 403
    with get_migration_engine().begin() as connection:
        count = connection.execute(text("SELECT count(*) FROM platform_administrators")).scalar_one()
    login(client, "admin@acme.test")
    assert client.get("/api/v1/members").status_code == 200
    with get_migration_engine().begin() as connection:
        assert connection.execute(text("SELECT count(*) FROM platform_administrators")).scalar_one() == count


def test_submission_read_without_break_glass_is_denied_and_audited(client: TestClient) -> None:
    attempt_id = _publish_and_submit(client)
    login(client, "platform@skillforge.test")
    denied = client.get(f"/api/v1/attempts/{attempt_id}/submissions")
    assert denied.status_code == 403, denied.text
    events = client.get("/api/v1/platform/audit-events")
    assert events.status_code == 200
    assert any(row["action"] == "authz.break_glass_required" for row in events.json()["data"])
    missing_reason = client.post(
        "/api/v1/break-glass",
        json={"organizationId": str(uuid4()), "reason": "short", "durationMinutes": 15},
    )
    assert missing_reason.status_code == 422
    with get_migration_engine().begin() as connection:
        organization_id = connection.execute(text("SELECT id FROM organizations WHERE slug = 'acme'")).scalar_one()
    opened = client.post(
        "/api/v1/break-glass",
        json={"organizationId": str(organization_id), "reason": "Incident review for support", "durationMinutes": 15},
    )
    assert opened.status_code == 201, opened.text
    allowed = client.get(f"/api/v1/attempts/{attempt_id}/submissions")
    assert allowed.status_code == 200, allowed.text
    assert allowed.json()["data"]
    events = client.get("/api/v1/platform/audit-events").json()["data"]
    by_action = {row["action"]: row["seq"] for row in events}
    assert by_action["break_glass.opened"] < by_action["break_glass.submission_read"]
    assert "payload" not in str(events)
    login(client, "interviewer@acme.test")
    scored = client.get(f"/api/v1/attempts/{attempt_id}/submissions")
    assert scored.status_code == 200, scored.text


def test_expired_break_glass_grant_cannot_read_submissions(client: TestClient) -> None:
    attempt_id = _publish_and_submit(client)
    login(client, "platform@skillforge.test")
    with get_migration_engine().begin() as connection:
        organization_id = connection.execute(text("SELECT id FROM organizations WHERE slug = 'acme'")).scalar_one()
        user_id = connection.execute(text("SELECT id FROM users WHERE email = 'platform@skillforge.test'")).scalar_one()
        connection.execute(
            text(
                """
                INSERT INTO break_glass_grants (id, user_id, organization_id, reason, created_at, expires_at)
                VALUES (
                  gen_random_uuid(), :user_id, :organization_id, 'Expired review window',
                  now() - interval '61 minutes', now() - interval '1 minute'
                )
                """
            ),
            {"user_id": user_id, "organization_id": organization_id},
        )
    denied = client.get(f"/api/v1/attempts/{attempt_id}/submissions")
    assert denied.status_code == 403


def test_platform_administrator_can_suspend_an_organization_and_cannot_read_candidates(client: TestClient) -> None:
    login(client, "platform@skillforge.test")
    created = client.post("/api/v1/organizations", json={"slug": f"hold-{uuid4().hex[:8]}", "name": "Hold Org"})
    assert created.status_code == 201, created.text
    organization_id = created.json()["id"]
    suspended = client.post(f"/api/v1/organizations/{organization_id}:suspend")
    assert suspended.status_code == 200, suspended.text
    assert suspended.json()["status"] == "suspended"
    missing = client.post(f"/api/v1/organizations/{uuid4()}:suspend")
    assert missing.status_code == 404
    too_long = client.post(
        "/api/v1/break-glass",
        json={"organizationId": organization_id, "reason": "Need access for incident review", "durationMinutes": 61},
    )
    assert too_long.status_code == 422
    refused = client.get("/api/v1/candidates")
    assert refused.status_code == 403
    unknown = client.get(f"/api/v1/attempts/{uuid4()}/submissions")
    assert unknown.status_code == 404


def test_staff_submission_read_hides_another_tenant(client: TestClient) -> None:
    attempt_id = _publish_and_submit(client)
    login(client, "interviewer@acme.test")
    visible = client.get(f"/api/v1/attempts/{attempt_id}/submissions")
    assert visible.status_code == 200, visible.text
    hidden = client.get(f"/api/v1/attempts/{uuid4()}/submissions")
    assert hidden.status_code == 404


def test_a_grant_for_one_organization_does_not_open_another(client: TestClient) -> None:
    attempt_id = _publish_and_submit(client)
    login(client, "platform@skillforge.test")
    other = client.post("/api/v1/organizations", json={"slug": f"other-{uuid4().hex[:8]}", "name": "Other"}).json()["id"]
    opened = client.post(
        "/api/v1/break-glass",
        json={"organizationId": other, "reason": "Incident review in another tenant", "durationMinutes": 5},
    )
    assert opened.status_code == 201, opened.text
    assert client.get(f"/api/v1/attempts/{attempt_id}/submissions").status_code == 403


def test_the_database_refuses_to_extend_or_lengthen_a_grant(client: TestClient) -> None:
    login(client, "platform@skillforge.test")
    with get_migration_engine().begin() as connection:
        organization_id = connection.execute(text("SELECT id FROM organizations WHERE slug = 'acme'")).scalar_one()
    opened = client.post(
        "/api/v1/break-glass",
        json={"organizationId": str(organization_id), "reason": "Incident review for support", "durationMinutes": 10},
    )
    grant_id = opened.json()["id"]
    app_engine = create_engine(get_settings().database_url)
    with app_engine.connect() as connection:
        with pytest.raises(ProgrammingError):
            with connection.begin():
                connection.execute(text("SELECT set_config('app.platform_admin', 'on', true)"))
                connection.execute(
                    text("UPDATE break_glass_grants SET expires_at = expires_at + interval '1 day' WHERE id = :id"),
                    {"id": grant_id},
                )
    app_engine.dispose()
    with get_migration_engine().begin() as connection:
        user_id = connection.execute(text("SELECT id FROM users WHERE email = 'platform@skillforge.test'")).scalar_one()
        with pytest.raises(IntegrityError):
            with connection.begin_nested():
                connection.execute(
                    text(
                        """
                        INSERT INTO break_glass_grants (id, user_id, organization_id, reason, expires_at)
                        VALUES (gen_random_uuid(), :user_id, :organization_id, 'Too long a window', now() + interval '61 minutes')
                        """
                    ),
                    {"user_id": user_id, "organization_id": organization_id},
                )


def _acme_id():
    with get_migration_engine().begin() as connection:
        return connection.execute(text("SELECT id FROM organizations WHERE slug = 'acme'")).scalar_one()


def test_a_grant_can_be_revoked_early_and_never_reinstated(client: TestClient) -> None:
    attempt_id = _publish_and_submit(client)
    organization_id = _acme_id()
    login(client, "platform@skillforge.test")
    opened = client.post(
        "/api/v1/break-glass",
        json={"organizationId": str(organization_id), "reason": "Incident review for support", "durationMinutes": 30},
    )
    grant_id = opened.json()["id"]
    assert client.get(f"/api/v1/attempts/{attempt_id}/submissions").status_code == 200
    active = client.get("/api/v1/break-glass", params={"active": "true"}).json()["data"]
    assert [row["id"] for row in active] == [grant_id]
    revoked = client.post(f"/api/v1/break-glass/{grant_id}:revoke")
    assert revoked.status_code == 200, revoked.text
    assert revoked.json()["active"] is False and revoked.json()["revokedAt"]
    again = client.post(f"/api/v1/break-glass/{grant_id}:revoke")
    assert again.status_code == 200
    assert again.json()["revokedAt"] == revoked.json()["revokedAt"]
    assert client.get("/api/v1/break-glass", params={"active": "true"}).json()["data"] == []
    assert client.get(f"/api/v1/attempts/{attempt_id}/submissions").status_code == 403
    assert client.post(f"/api/v1/break-glass/{uuid4()}:revoke").status_code == 404

    with get_migration_engine().begin() as connection:
        user_id = connection.execute(text("SELECT id FROM users WHERE email = 'platform@skillforge.test'")).scalar_one()
    app_engine = create_engine(get_settings().database_url)
    with app_engine.connect() as connection:
        with pytest.raises(ProgrammingError, match="can only be revoked once"):
            with connection.begin():
                connection.execute(text("SELECT set_config('app.current_user_id', :id, true)"), {"id": str(user_id)})
                connection.execute(text("SELECT set_config('app.platform_admin', 'on', true)"))
                connection.execute(text("UPDATE break_glass_grants SET revoked_at = NULL WHERE id = :id"), {"id": grant_id})
    app_engine.dispose()
    assert client.get(f"/api/v1/attempts/{attempt_id}/submissions").status_code == 403

    # The platform trail is shared by every test in the run, so count this grant's revocations only.
    revocations = [
        row for row in client.get("/api/v1/platform/audit-events").json()["data"] if row["action"] == "break_glass.revoked" and row["resourceId"] == grant_id
    ]
    assert len(revocations) == 1


def test_the_organization_sees_break_glass_access_in_its_own_audit_trail(client: TestClient) -> None:
    attempt_id = _publish_and_submit(client)
    organization_id = _acme_id()
    login(client, "platform@skillforge.test")
    grant_id = client.post(
        "/api/v1/break-glass",
        json={"organizationId": str(organization_id), "reason": "Incident review for support", "durationMinutes": 15},
    ).json()["id"]
    assert client.get(f"/api/v1/attempts/{attempt_id}/submissions").status_code == 200
    assert client.post(f"/api/v1/break-glass/{grant_id}:revoke").status_code == 200
    login(client, "auditor@acme.test")
    trail = client.get("/api/v1/audit-events", params={"limit": 100})
    assert trail.status_code == 200, trail.text
    actions = [row["action"] for row in trail.json()["data"]]
    assert {"break_glass.opened", "break_glass.submission_read", "break_glass.revoked"} <= set(actions)
    assert "payload" not in trail.text
    verified = client.post("/api/v1/audit-events:verify")
    assert verified.status_code == 200, verified.text
    assert verified.json()["verified"] is True

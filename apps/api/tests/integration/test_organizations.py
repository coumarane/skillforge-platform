"""US-002: membership and active organization."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import join_organization as _join
from tests.helpers import login

from skillforge.db import get_engine, get_migration_engine

ORGANIZATION_REQUIRED = "urn:skillforge:problem:organization-required"


def _organization_id(slug: str) -> str:
    with get_migration_engine().begin() as connection:
        return str(connection.execute(text("SELECT id FROM organizations WHERE slug = :slug"), {"slug": slug}).scalar_one())


def _audit(action: str, organization_id: str) -> list[dict]:
    with get_migration_engine().begin() as connection:
        rows = connection.execute(
            text("SELECT organization_id, metadata FROM audit_events WHERE action = :action AND organization_id = :organization_id"),
            {"action": action, "organization_id": organization_id},
        ).mappings()
        return [dict(row) for row in rows]


def _choose(client: TestClient, organization_id: str):
    return client.post("/api/v1/me/organization", json={"organizationId": organization_id})


def _window() -> dict[str, str]:
    now = datetime.now(UTC)
    return {"windowStart": (now - timedelta(minutes=5)).isoformat(), "windowEnd": (now + timedelta(hours=2)).isoformat()}


def test_a_single_membership_is_active_at_sign_in(client: TestClient) -> None:
    login(client, "recruiter@acme.test")
    me = client.get("/api/v1/me").json()
    assert me["activeOrganization"] == {"organizationId": _organization_id("acme"), "slug": "acme", "name": "Acme Engineering", "roles": ["recruiter"]}
    assert me["memberships"] == [me["activeOrganization"]]
    assert "assessments.invite" in me["permissions"]


def test_two_memberships_require_a_choice_before_staff_routes(client: TestClient) -> None:
    globex = _join("admin@acme.test", "globex", "interviewer")
    login(client, "admin@acme.test")
    me = client.get("/api/v1/me").json()
    assert me["organizationId"] is None
    assert me["activeOrganization"] is None
    assert [(m["slug"], m["roles"]) for m in me["memberships"]] == [("acme", ["organization_administrator"]), ("globex", ["interviewer"])]
    # No organization permissions until one is chosen (admin@ is also a platform administrator).
    assert [p for p in me["permissions"] if not p.startswith("platform.")] == []

    blocked = client.post(
        "/api/v1/events", json={"challengeVersionId": "00000000-0000-7000-8000-000000000000", "title": "x", "durationSeconds": 60, **_window()}
    )
    assert blocked.status_code == 403
    assert blocked.json()["type"] == ORGANIZATION_REQUIRED
    listed = client.get("/api/v1/audit-events")
    assert listed.status_code == 422
    assert listed.json()["type"] == "urn:skillforge:problem:validation"
    # Sign-in with no tenant chosen writes nothing to a tenant audit trail yet.
    assert _audit("auth.login", globex) == []
    assert _audit("auth.login", _organization_id("acme")) == []


def test_the_choice_sets_permissions_and_the_tenant_for_later_requests(client: TestClient) -> None:
    acme = _organization_id("acme")
    globex = _join("admin@acme.test", "globex", "interviewer")
    login(client, "admin@acme.test")

    chosen = _choose(client, acme)
    assert chosen.status_code == 200, chosen.text
    assert chosen.json()["activeOrganization"]["slug"] == "acme"
    me = client.get("/api/v1/me").json()
    assert me["activeOrganization"]["slug"] == "acme"
    assert "org.members.manage" in me["permissions"]
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": "acme-only",
            "type": "single_choice",
            "title": "Primary key",
            "instructionsMarkdown": "Choose one.",
            "difficulty": "beginner",
            "options": [{"id": "a", "markdown": "Yes"}, {"id": "b", "markdown": "No"}],
            "correctOptionIds": ["a"],
        },
    )
    assert created.status_code == 200, created.text
    version_id = created.json()["versionId"]
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200

    switched = _choose(client, globex)
    assert switched.status_code == 200, switched.text
    me = client.get("/api/v1/me").json()
    assert me["activeOrganization"]["slug"] == "globex"
    # Permissions follow the role in the active organization: Interviewer in Globex.
    assert "assessments.score" in me["permissions"]
    assert "org.members.manage" not in me["permissions"]
    assert "challenges.write" not in me["permissions"]
    # The same session now sees Globex only: an Acme id is 404, not 403.
    hidden = client.post("/api/v1/events", json={"challengeVersionId": version_id, "title": "Cross", "durationSeconds": 600, **_window()})
    assert hidden.status_code == 404, hidden.text

    back = _choose(client, acme)
    assert back.status_code == 200
    reused = client.post("/api/v1/events", json={"challengeVersionId": version_id, "title": "Same", "durationSeconds": 600, **_window()})
    assert reused.status_code == 200, reused.text

    assert [row["metadata"]["via"] for row in _audit("auth.login", acme)] == ["organization_selection"]
    assert len(_audit("auth.organization_switched", globex)) == 1
    assert len(_audit("auth.organization_switched", acme)) == 1
    # The other tenant's id never lands in this tenant's audit metadata.
    assert globex not in str(_audit("auth.login", acme) + _audit("auth.organization_switched", acme))


@pytest.mark.parametrize(
    ("membership_status", "organization_status", "role"),
    [
        ("suspended", "active", "recruiter"),
        ("removed", "active", "recruiter"),
        ("active", "suspended", "recruiter"),
        ("active", "active", "candidate"),
    ],
)
def test_only_active_staff_memberships_can_be_chosen(client: TestClient, membership_status: str, organization_status: str, role: str) -> None:
    other = _join("recruiter@acme.test", "initech", role, membership_status=membership_status, organization_status=organization_status)
    login(client, "recruiter@acme.test")
    me = client.get("/api/v1/me").json()
    # Still a single usable membership, so Acme is active and Initech is not offered.
    assert [m["slug"] for m in me["memberships"]] == ["acme"]
    assert me["activeOrganization"]["slug"] == "acme"
    refused = _choose(client, other)
    assert refused.status_code == 404
    assert client.get("/api/v1/me").json()["activeOrganization"]["slug"] == "acme"


def test_choosing_an_unknown_or_foreign_organization_is_404(client: TestClient) -> None:
    foreign = _join("author@acme.test", "umbrella", "challenge_author")
    login(client, "recruiter@acme.test")
    for value in (foreign, "00000000-0000-7000-8000-000000000000", "not-a-uuid", ""):
        assert _choose(client, value).status_code == 404, value
    assert client.post("/api/v1/me/organization", json={}).status_code == 404


def test_choosing_needs_a_session_and_the_csrf_token(client: TestClient) -> None:
    acme = _organization_id("acme")
    client.cookies.clear()
    assert _choose(client, acme).status_code == 403  # CSRF is bound to the session cookie, so no session is refused
    login(client, "recruiter@acme.test")
    client.headers.pop("x-csrf-token")
    assert _choose(client, acme).status_code == 403


def test_a_candidate_session_cannot_choose_a_staff_organization(client: TestClient) -> None:
    login(client, "author@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": "candidate-scope",
            "type": "single_choice",
            "title": "Primary key",
            "instructionsMarkdown": "Choose one.",
            "difficulty": "beginner",
            "options": [{"id": "a", "markdown": "Yes"}, {"id": "b", "markdown": "No"}],
            "correctOptionIds": ["a"],
        },
    )
    version_id = created.json()["versionId"]
    client.post(f"/api/v1/challenge-versions/{version_id}:publish")
    login(client, "recruiter@acme.test")
    event = client.post("/api/v1/events", json={"challengeVersionId": version_id, "title": "E", "durationSeconds": 600, **_window()})
    invited = client.post("/api/v1/invitations", json={"eventId": event.json()["eventId"], "email": "cand@example.test", "displayName": "Cand"})
    client.cookies.clear()
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": invited.json()["token"]})
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    me = client.get("/api/v1/me").json()
    assert me["memberships"] == []
    assert _choose(client, _organization_id("acme")).status_code == 404


def test_memberships_function_returns_only_the_current_users_rows() -> None:
    _join("admin@acme.test", "globex", "interviewer")
    with get_engine().begin() as connection:
        assert connection.execute(text("SELECT count(*) FROM skillforge_staff_memberships()")).scalar_one() == 0
        user_id = connection.execute(text("SELECT id FROM users WHERE email = 'recruiter@acme.test'")).scalar_one()
        connection.execute(text("SELECT set_config('app.current_user_id', :id, true)"), {"id": str(user_id)})
        assert connection.execute(text("SELECT slug FROM skillforge_staff_memberships()")).scalars().all() == ["acme"]
        # The runtime role still cannot read another organization's roles directly.
        assert connection.execute(text("SELECT count(*) FROM membership_roles")).scalar_one() == 0

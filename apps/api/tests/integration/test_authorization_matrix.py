"""Every permission-declared route, called by every role, under forced RLS.

A role without the declared permission gets 403 with a problem body before the handler runs. A role
with it gets past the declaration: the ids are random, so the handler answers 404 (or 200 for a create
or a list), never 401 or 403.
"""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import text
from tests.helpers import join_organization, login

from skillforge.authorization import declared_access
from skillforge.db import get_migration_engine
from skillforge.permissions import ROLE_PERMISSIONS

FORBIDDEN = "urn:skillforge:problem:forbidden"


def _probes() -> dict[str, tuple[str, str, dict | None]]:
    """One request per permission-declared route: method, concrete path, JSON body."""
    some = lambda: str(uuid4())  # noqa: E731
    now = datetime.now(UTC)
    return {
        "POST /api/v1/challenges": (
            "POST",
            "/api/v1/challenges",
            {
                "slug": f"probe-{uuid4().hex[:12]}",
                "type": "single_choice",
                "title": "Probe",
                "options": [{"id": "a", "markdown": "a"}, {"id": "b", "markdown": "b"}],
                "correctOptionIds": ["a"],
            },
        ),
        "GET /api/v1/challenges": ("GET", "/api/v1/challenges", None),
        "GET /api/v1/challenges/{challenge_id}": ("GET", f"/api/v1/challenges/{some()}", None),
        "GET /api/v1/challenge-versions/{version_id}": ("GET", f"/api/v1/challenge-versions/{some()}", None),
        "PATCH /api/v1/challenge-versions/{version_id}": ("PATCH", f"/api/v1/challenge-versions/{some()}", {"version": 1, "title": "Probe"}),
        "GET /api/v1/challenge-versions/{version_id}:preview": ("GET", f"/api/v1/challenge-versions/{some()}:preview", None),
        "POST /api/v1/challenge-versions/{version_id}:publish": ("POST", f"/api/v1/challenge-versions/{some()}:publish", None),
        "POST /api/v1/challenge-versions/{version_id}:submit-review": ("POST", f"/api/v1/challenge-versions/{some()}:submit-review", None),
        "POST /api/v1/challenge-versions/{version_id}:archive": ("POST", f"/api/v1/challenge-versions/{some()}:archive", None),
        "POST /api/v1/challenges/{challenge_id}/versions": ("POST", f"/api/v1/challenges/{some()}/versions", None),
        "POST /api/v1/challenges/{challenge_id}:duplicate": ("POST", f"/api/v1/challenges/{some()}:duplicate", None),
        "PUT /api/v1/challenge-versions/{version_id}/prerequisites": (
            "PUT",
            f"/api/v1/challenge-versions/{some()}/prerequisites",
            {"prerequisiteVersionIds": []},
        ),
        "POST /api/v1/challenge-versions/{version_id}/assets": ("POST", f"/api/v1/challenge-versions/{some()}/assets", None),
        "GET /api/v1/assets/{asset_id}": ("GET", f"/api/v1/assets/{some()}", None),
        "GET /api/v1/challenge-categories": ("GET", "/api/v1/challenge-categories", None),
        "POST /api/v1/challenge-categories": ("POST", "/api/v1/challenge-categories", {"name": f"Probe {uuid4().hex[:8]}"}),
        "GET /api/v1/assessments": ("GET", "/api/v1/assessments", None),
        "POST /api/v1/assessments": ("POST", "/api/v1/assessments", {"title": "Probe template"}),
        "GET /api/v1/assessments/{assessment_id}": ("GET", f"/api/v1/assessments/{some()}", None),
        "GET /api/v1/assessments/{assessment_id}/completion": ("GET", f"/api/v1/assessments/{some()}/completion", None),
        "PATCH /api/v1/assessments/{assessment_id}": ("PATCH", f"/api/v1/assessments/{some()}", {"version": 1, "title": "Probe"}),
        "POST /api/v1/assessments/{assessment_id}/items": (
            "POST",
            f"/api/v1/assessments/{some()}/items",
            {"challengeVersionId": some(), "weight": 1},
        ),
        "GET /api/v1/events": ("GET", "/api/v1/events", None),
        "POST /api/v1/events/{event_id}:open": ("POST", f"/api/v1/events/{some()}:open", None),
        "POST /api/v1/events": (
            "POST",
            "/api/v1/events",
            {"challengeVersionId": some(), "title": "Probe", "windowStart": now.isoformat(), "windowEnd": (now + timedelta(hours=1)).isoformat()},
        ),
        "GET /api/v1/events/{event_id}": ("GET", f"/api/v1/events/{some()}", None),
        "GET /api/v1/events/{event_id}/assignments": ("GET", f"/api/v1/events/{some()}/assignments", None),
        "POST /api/v1/events/{event_id}:close": ("POST", f"/api/v1/events/{some()}:close", None),
        "POST /api/v1/events/{event_id}:cancel": ("POST", f"/api/v1/events/{some()}:cancel", {"cancelInProgress": False}),
        "POST /api/v1/events/{event_id}:reschedule": (
            "POST",
            f"/api/v1/events/{some()}:reschedule",
            {"windowStart": now.isoformat(), "windowEnd": (now + timedelta(hours=1)).isoformat()},
        ),
        "POST /api/v1/invitations": ("POST", "/api/v1/invitations", {"eventId": some(), "email": "probe@example.test"}),
        "POST /api/v1/invitations:batch": (
            "POST",
            "/api/v1/invitations:batch",
            {"eventId": some(), "rows": [{"email": "probe-batch@example.test"}]},
        ),
        "PATCH /api/v1/assignments/{assignment_id}": (
            "PATCH",
            f"/api/v1/assignments/{some()}",
            {"accommodationSeconds": 60},
        ),
        "POST /api/v1/attempts": ("POST", "/api/v1/attempts", {"assignmentId": some()}),
        "GET /api/v1/attempts/{attempt_id}": ("GET", f"/api/v1/attempts/{some()}", None),
        "PUT /api/v1/attempts/{attempt_id}/items/{item_id}/draft": (
            "PUT",
            f"/api/v1/attempts/{some()}/items/{some()}/draft",
            {"draft": {"selected": ["a"]}, "draftVersion": 0},
        ),
        "POST /api/v1/attempts/{attempt_id}:submit": ("POST", f"/api/v1/attempts/{some()}:submit", None),
        "GET /api/v1/attempts/{attempt_id}/items/{item_id}/evaluations": (
            "GET",
            f"/api/v1/attempts/{some()}/items/{some()}/evaluations",
            None,
        ),
        "GET /api/v1/attempts/{attempt_id}/notes": ("GET", f"/api/v1/attempts/{some()}/notes", None),
        "POST /api/v1/attempts/{attempt_id}/notes": ("POST", f"/api/v1/attempts/{some()}/notes", {"body": "Follow up."}),
        "POST /api/v1/manual-reviews": ("POST", "/api/v1/manual-reviews", {"attemptId": some(), "itemId": some(), "score": 1}),
        "POST /api/v1/attempts/{attempt_id}/report:publish": ("POST", f"/api/v1/attempts/{some()}/report:publish", None),
        "GET /api/v1/attempts/{attempt_id}/report": ("GET", f"/api/v1/attempts/{some()}/report", None),
        "GET /api/v1/attempts/{attempt_id}/report.csv": ("GET", f"/api/v1/attempts/{some()}/report.csv", None),
        "POST /api/v1/candidates/{candidate_id}:export": ("POST", f"/api/v1/candidates/{some()}:export", None),
        "POST /api/v1/candidates/{candidate_id}:delete": ("POST", f"/api/v1/candidates/{some()}:delete", None),
        "PATCH /api/v1/organizations/{organization_id}": ("PATCH", f"/api/v1/organizations/{some()}", {"version": 1}),
        "POST /api/v1/candidates/{candidate_id}:hold": ("POST", f"/api/v1/candidates/{some()}:hold", None),
        "POST /api/v1/candidates/{candidate_id}:release-hold": ("POST", f"/api/v1/candidates/{some()}:release-hold", None),
        "POST /api/v1/attempts/{attempt_id}:observation": ("POST", f"/api/v1/attempts/{some()}:observation", {"enabled": True}),
        "POST /api/v1/attempts/{attempt_id}:observe": ("POST", f"/api/v1/attempts/{some()}:observe", None),
        "POST /api/v1/attempts/{attempt_id}/workspace": ("POST", f"/api/v1/attempts/{some()}/workspace", {}),
        "GET /api/v1/audit-events": ("GET", "/api/v1/audit-events", None),
        "POST /api/v1/organizations/{organization_id}:suspend": (
            "POST",
            f"/api/v1/organizations/{uuid4()}:suspend",
            None,
        ),
        "POST /api/v1/audit-events:verify": ("POST", "/api/v1/audit-events:verify", {}),
        "GET /api/v1/members/{membership_id}": ("GET", f"/api/v1/members/{some()}", None),
        "PUT /api/v1/members/{membership_id}/roles": ("PUT", f"/api/v1/members/{some()}/roles", {"roles": ["recruiter"]}),
        "POST /api/v1/members/{membership_id}:suspend": ("POST", f"/api/v1/members/{some()}:suspend", {}),
        "POST /api/v1/members/{membership_id}:reactivate": ("POST", f"/api/v1/members/{some()}:reactivate", None),
        "DELETE /api/v1/members/{membership_id}": ("DELETE", f"/api/v1/members/{some()}", None),
        "GET /api/v1/member-invitations": ("GET", "/api/v1/member-invitations", None),
        "POST /api/v1/member-invitations": (
            "POST",
            "/api/v1/member-invitations",
            {"email": "probe-member@example.test", "roles": ["recruiter"]},
        ),
        "POST /api/v1/member-invitations/{invitation_id}:revoke": ("POST", f"/api/v1/member-invitations/{some()}:revoke", None),
        "GET /api/v1/candidates": ("GET", "/api/v1/candidates", None),
        "POST /api/v1/candidates": (
            "POST",
            "/api/v1/candidates",
            {"email": f"probe-{uuid4().hex[:12]}@example.test", "displayName": "Probe"},
        ),
        "GET /api/v1/candidates/{candidate_id}": ("GET", f"/api/v1/candidates/{some()}", None),
        "PATCH /api/v1/candidates/{candidate_id}": ("PATCH", f"/api/v1/candidates/{some()}", {"displayName": "Probe"}),
        "POST /api/v1/candidates/{candidate_id}:withdraw": ("POST", f"/api/v1/candidates/{some()}:withdraw", None),
        "POST /api/v1/candidates/{candidate_id}:archive": ("POST", f"/api/v1/candidates/{some()}:archive", None),
        "POST /api/v1/organizations": ("POST", "/api/v1/organizations", {"slug": f"probe-{uuid4().hex[:8]}", "name": "Probe"}),
        "GET /api/v1/organizations": ("GET", "/api/v1/organizations", None),
        "POST /api/v1/break-glass": (
            "POST",
            "/api/v1/break-glass",
            {"organizationId": some(), "reason": "Need access for incident review", "durationMinutes": 15},
        ),
        "GET /api/v1/break-glass": ("GET", "/api/v1/break-glass", None),
        "POST /api/v1/break-glass/{grant_id}:revoke": ("POST", f"/api/v1/break-glass/{some()}:revoke", None),
        "GET /api/v1/platform/audit-events": ("GET", "/api/v1/platform/audit-events", None),
        "GET /api/v1/attempts/{attempt_id}/submissions": ("GET", f"/api/v1/attempts/{some()}/submissions", None),
        "GET /api/v1/positions": ("GET", "/api/v1/positions", None),
        "POST /api/v1/positions": ("POST", "/api/v1/positions", {"title": "Probe role"}),
        "GET /api/v1/teams": ("GET", "/api/v1/teams", None),
        "POST /api/v1/teams": ("POST", "/api/v1/teams", {"name": f"Probe {uuid4().hex[:8]}"}),
        "GET /api/v1/teams/{team_id}": ("GET", f"/api/v1/teams/{some()}", None),
        "POST /api/v1/teams/{team_id}/members": ("POST", f"/api/v1/teams/{some()}/members", {"membershipId": some()}),
    }


def _routes_by_kind(kind: str) -> dict[str, tuple[str, ...]]:
    from skillforge.main import app

    routes = {}
    found = []
    for route in app.routes:
        if isinstance(route, APIRoute):
            found.append(route)
        original = getattr(route, "original_router", None)
        if original is not None:
            found.extend(item for item in original.routes if isinstance(item, APIRoute))
    for route in found:
        access = declared_access(route.dependant)[0]
        if access.kind == kind:
            for method in route.methods:
                routes[f"{method} {route.path}"] = access.permissions
    return routes


def _declared() -> dict[str, tuple[str, ...]]:
    return _routes_by_kind("permission")


def _signed_in() -> dict[str, tuple[str, ...]]:
    return _routes_by_kind("signed_in")


def _signed_in_probes(organization_id: str) -> dict[str, tuple[str, str, dict | None]]:
    """One request per signed_in route. Logout is last because it revokes the session."""
    return {
        "GET /api/v1/me": ("GET", "/api/v1/me", None),
        "GET /api/v1/members": ("GET", "/api/v1/members", None),
        "GET /api/v1/organizations/{organization_id}": ("GET", f"/api/v1/organizations/{organization_id}", None),
        "POST /api/v1/me/organization": ("POST", "/api/v1/me/organization", {"organizationId": organization_id}),
        "POST /api/v1/auth/logout": ("POST", "/api/v1/auth/logout", None),
    }


def _candidate_session(client: TestClient) -> None:
    login(client, "admin@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": "matrix",
            "type": "single_choice",
            "title": "Matrix",
            "options": [{"id": "a", "markdown": "a"}, {"id": "b", "markdown": "b"}],
            "correctOptionIds": ["a"],
        },
    )
    version_id = created.json()["versionId"]
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    now = datetime.now(UTC)
    event = client.post(
        "/api/v1/events",
        json={
            "challengeVersionId": version_id,
            "title": "Matrix",
            "windowStart": (now - timedelta(minutes=5)).isoformat(),
            "windowEnd": (now + timedelta(hours=1)).isoformat(),
        },
    )
    invited = client.post("/api/v1/invitations", json={"eventId": event.json()["eventId"], "email": "matrix@example.test"})
    token = invited.json()["token"]
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": token})
    assert redeemed.status_code == 200, redeemed.text
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]


def test_every_permission_route_has_a_probe() -> None:
    assert set(_declared()) == set(_probes())


def test_every_signed_in_route_has_a_probe() -> None:
    assert set(_signed_in()) == set(_signed_in_probes(str(uuid4())))


ROLES = {
    "organization_administrator": "admin@acme.test",
    "challenge_author": "author@acme.test",
    "recruiter": "recruiter@acme.test",
    "interviewer": "interviewer@acme.test",
    "auditor": "auditor@acme.test",
    "candidate": None,
}


@pytest.mark.parametrize("role", list(ROLES))
def test_each_role_reaches_exactly_the_routes_its_permissions_allow(client: TestClient, role: str) -> None:
    if ROLES[role] is None:
        _candidate_session(client)
    else:
        login(client, ROLES[role])
    held = set(client.get("/api/v1/me").json()["permissions"])
    # The seeded roles, the session and the code agree. admin@acme.test is also a platform administrator.
    assert held - {"platform.organizations.manage", "platform.audit.read"} == ROLE_PERMISSIONS[role]

    allowed, refused = [], []
    for name, (method, path, body) in _probes().items():
        response = client.request(method, path, json=body)
        if held & set(_declared()[name]):
            assert response.status_code not in (401, 403), f"{role} {name}: {response.status_code} {response.text}"
            allowed.append(name)
        else:
            assert response.status_code == 403, f"{role} {name}: {response.status_code} {response.text}"
            problem = response.json()
            assert problem["type"] == FORBIDDEN and problem["status"] == 403 and "missing permission" in problem["detail"]
            refused.append(name)
    # Every role is refused something, and every role but none is allowed something.
    assert refused, role
    assert allowed, role


def test_platform_administrator_gains_no_organization_permission(client: TestClient) -> None:
    """admin@acme.test is a platform administrator and an Interviewer in Globex: in Globex it can do only what an Interviewer can."""
    globex = join_organization("admin@acme.test", "globex", "interviewer")
    login(client, "admin@acme.test")
    assert client.post("/api/v1/me/organization", json={"organizationId": globex}).status_code == 200
    held = set(client.get("/api/v1/me").json()["permissions"])
    assert held == ROLE_PERMISSIONS["interviewer"] | {"platform.organizations.manage", "platform.audit.read"}
    for name in ("POST /api/v1/candidates/{candidate_id}:delete", "POST /api/v1/invitations", "POST /api/v1/challenges"):
        method, path, body = _probes()[name]
        assert client.request(method, path, json=body).status_code == 403, name
    listed = client.get("/api/v1/audit-events")
    assert listed.status_code == 422
    with get_migration_engine().begin() as connection:
        acme_id = connection.execute(text("SELECT id FROM organizations WHERE slug = 'acme'")).scalar_one()
    acme = client.get("/api/v1/audit-events", params={"organizationId": str(acme_id)})
    assert acme.status_code == 200, acme.text


def test_a_session_without_an_active_organization_is_asked_to_choose(client: TestClient) -> None:
    join_organization("recruiter@acme.test", "initech", "auditor")
    login(client, "recruiter@acme.test")
    response = client.get("/api/v1/audit-events")
    assert response.status_code == 403
    assert response.json()["type"] == "urn:skillforge:problem:organization-required"


def test_no_session_is_401_on_a_permission_route(client: TestClient) -> None:
    client.cookies.clear()
    assert client.get("/api/v1/audit-events").status_code == 401


def test_no_session_is_401_on_every_signed_in_route(client: TestClient) -> None:
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    for name, (method, path, body) in _signed_in_probes(str(uuid4())).items():
        response = client.request(method, path, json=body)
        # Mutating routes check CSRF before the session, so an anonymous POST is 403.
        expected = {401} if method == "GET" else {401, 403}
        assert response.status_code in expected, f"{name}: {response.status_code} {response.text}"


@pytest.mark.parametrize("role", list(ROLES))
def test_each_role_reaches_signed_in_routes(client: TestClient, role: str) -> None:
    if ROLES[role] is None:
        _candidate_session(client)
    else:
        login(client, ROLES[role])
    organization_id = client.get("/api/v1/me").json()["organizationId"] or str(uuid4())
    probes = _signed_in_probes(organization_id)
    logout = probes.pop("POST /api/v1/auth/logout")
    for name, (method, path, body) in probes.items():
        response = client.request(method, path, json=body)
        assert response.status_code != 401, f"{role} {name}: {response.status_code} {response.text}"
    method, path, body = logout
    assert client.request(method, path, json=body).status_code != 401


def test_exam_shell_candidate_attempt_omits_the_answer_key(client: TestClient) -> None:
    """The examination shell reads GET /attempts/{id}. That projection must not include the key."""
    login(client, "admin@acme.test")
    created = client.post(
        "/api/v1/challenges",
        json={
            "slug": "exam-shell-matrix",
            "type": "single_choice",
            "title": "Exam shell",
            "options": [{"id": "a", "markdown": "a"}, {"id": "b", "markdown": "b"}],
            "correctOptionIds": ["a"],
        },
    )
    version_id = created.json()["versionId"]
    assert client.post(f"/api/v1/challenge-versions/{version_id}:publish").status_code == 200
    now = datetime.now(UTC)
    event = client.post(
        "/api/v1/events",
        json={
            "challengeVersionId": version_id,
            "title": "Exam shell",
            "windowStart": (now - timedelta(minutes=5)).isoformat(),
            "windowEnd": (now + timedelta(hours=1)).isoformat(),
        },
    )
    invited = client.post("/api/v1/invitations", json={"eventId": event.json()["eventId"], "email": "exam-shell@example.test"})
    assignment_id = invited.json()["assignmentId"]
    token = invited.json()["token"]
    client.cookies.clear()
    client.headers.pop("x-csrf-token", None)
    redeemed = client.post("/api/v1/invitations:redeem", json={"token": token})
    assert redeemed.status_code == 200, redeemed.text
    client.headers["x-csrf-token"] = redeemed.cookies["sf_csrf"]
    started = client.post("/api/v1/attempts", json={"assignmentId": assignment_id})
    assert started.status_code == 200, started.text
    view = client.get(f"/api/v1/attempts/{started.json()['attemptId']}")
    assert view.status_code == 200, view.text
    assert "correctOptionIds" not in view.text
    assert "attempts.take" in client.get("/api/v1/me").json()["permissions"]

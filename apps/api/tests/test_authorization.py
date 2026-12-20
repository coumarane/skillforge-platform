"""Route declarations and the permission catalog, checked without a database."""

import re
from pathlib import Path

import pytest
from fastapi.routing import APIRoute

from skillforge.authorization import declared_access, requires
from skillforge.errors import OrganizationRequired, PermissionDenied
from skillforge.main import app
from skillforge.permissions import (
    PERMISSIONS,
    PLATFORM_ADMINISTRATOR_PERMISSIONS,
    ROLE_PERMISSIONS,
    SCOPED_GRANTS,
    SCOPED_NOT_GRANTED,
)
from skillforge.services import require_any

SRS = Path(__file__).resolve().parents[3] / "docs" / "product" / "SOFTWARE_REQUIREMENTS_SPECIFICATION.md"
COLUMNS = {
    "Org Admin": "organization_administrator",
    "Author": "challenge_author",
    "Recruiter": "recruiter",
    "Interviewer": "interviewer",
    "Candidate": "candidate",
    "Auditor": "auditor",
    "Platform Admin": "platform_administrator",
}

# Every route and the access it declares. Changing a route's access means changing this table in the
# same review, so a loosened check cannot slip in unnoticed.
EXPECTED_ROUTES = {
    "GET /health": "public",
    "GET /ready": "public",
    "GET /api/v1/auth/login": "public",
    "GET /api/v1/auth/callback": "public",
    "POST /api/v1/auth/dev-login": "public",
    "POST /api/v1/invitations:redeem": "public",
    "POST /api/v1/auth/login:invitation": "public",
    "POST /api/v1/auth/logout": "signed_in",
    "GET /api/v1/me": "signed_in",
    "POST /api/v1/me/organization": "signed_in",
    "GET /api/v1/organizations/{organization_id}": "signed_in",
    "POST /api/v1/organizations": "platform.organizations.manage",
    "GET /api/v1/organizations": "platform.organizations.manage",
    "POST /api/v1/organizations/{organization_id}:suspend": "platform.organizations.manage",
    "POST /api/v1/break-glass": "platform.organizations.manage",
    "GET /api/v1/break-glass": "platform.organizations.manage",
    "POST /api/v1/break-glass/{grant_id}:revoke": "platform.organizations.manage",
    "GET /api/v1/platform/audit-events": "platform.audit.read",
    "GET /api/v1/attempts/{attempt_id}/submissions": "assessments.score | platform.organizations.manage",
    "PATCH /api/v1/organizations/{organization_id}": "org.settings.manage",
    "POST /api/v1/candidates/{candidate_id}:hold": "candidates.delete",
    "POST /api/v1/candidates/{candidate_id}:release-hold": "candidates.delete",
    "GET /api/v1/challenges": "challenges.read",
    "GET /api/v1/challenges/{challenge_id}": "challenges.read",
    "POST /api/v1/challenges": "challenges.write",
    "GET /api/v1/challenge-versions/{version_id}": "challenges.read",
    "PATCH /api/v1/challenge-versions/{version_id}": "challenges.write",
    "GET /api/v1/challenge-versions/{version_id}:preview": "challenges.write",
    "POST /api/v1/challenge-versions/{version_id}:publish": "challenges.publish",
    "POST /api/v1/challenge-versions/{version_id}:submit-review": "challenges.write",
    "POST /api/v1/challenge-versions/{version_id}:archive": "challenges.publish",
    "POST /api/v1/challenges/{challenge_id}/versions": "challenges.write",
    "POST /api/v1/challenges/{challenge_id}:duplicate": "challenges.write",
    "PUT /api/v1/challenge-versions/{version_id}/prerequisites": "challenges.write",
    "POST /api/v1/challenge-versions/{version_id}/assets": "challenges.write",
    "GET /api/v1/assets/{asset_id}": "challenges.read | attempts.take",
    "GET /api/v1/challenge-categories": "challenges.read",
    "POST /api/v1/challenge-categories": "challenges.write",
    "GET /api/v1/assessments": "assessments.read",
    "POST /api/v1/assessments": "assessments.write",
    "GET /api/v1/assessments/{assessment_id}": "assessments.read",
    "GET /api/v1/assessments/{assessment_id}/completion": "assessments.monitor",
    "PATCH /api/v1/assessments/{assessment_id}": "assessments.write",
    "POST /api/v1/assessments/{assessment_id}/items": "assessments.write",
    "GET /api/v1/events": "assessments.read",
    "POST /api/v1/events": "assessments.schedule",
    "GET /api/v1/events/{event_id}": "assessments.read",
    "GET /api/v1/events/{event_id}/assignments": "assessments.monitor",
    "POST /api/v1/events/{event_id}:open": "assessments.schedule",
    "POST /api/v1/events/{event_id}:close": "assessments.schedule",
    "POST /api/v1/events/{event_id}:cancel": "assessments.schedule",
    "POST /api/v1/events/{event_id}:reschedule": "assessments.schedule",
    "POST /api/v1/invitations": "assessments.invite",
    "POST /api/v1/invitations:batch": "assessments.invite",
    "PATCH /api/v1/assignments/{assignment_id}": "assessments.invite",
    "POST /api/v1/attempts": "attempts.take",
    "GET /api/v1/attempts/{attempt_id}": "attempts.take | assessments.monitor | assessments.score",
    "PUT /api/v1/attempts/{attempt_id}/items/{item_id}/draft": "attempts.take",
    "POST /api/v1/attempts/{attempt_id}:submit": "attempts.take",
    "GET /api/v1/attempts/{attempt_id}/items/{item_id}/evaluations": "assessments.score | assessments.monitor",
    "GET /api/v1/attempts/{attempt_id}/notes": "assessments.score | assessments.monitor",
    "POST /api/v1/attempts/{attempt_id}/notes": "assessments.score",
    "POST /api/v1/manual-reviews": "assessments.score",
    "POST /api/v1/attempts/{attempt_id}/report:publish": "reports.publish",
    "GET /api/v1/attempts/{attempt_id}/report": "reports.read",
    "GET /api/v1/attempts/{attempt_id}/report.csv": "reports.read",
    "POST /api/v1/candidates/{candidate_id}:export": "candidates.export",
    "POST /api/v1/candidates/{candidate_id}:delete": "candidates.delete",
    "POST /api/v1/attempts/{attempt_id}:observation": "workspaces.observe",
    "POST /api/v1/attempts/{attempt_id}:observe": "workspaces.observe",
    "POST /api/v1/attempts/{attempt_id}/workspace": "attempts.take",
    "GET /api/v1/audit-events": "org.audit.read | platform.audit.read",
    "POST /api/v1/audit-events:verify": "org.audit.read",
    "GET /api/v1/members": "signed_in",
    "GET /api/v1/members/{membership_id}": "org.members.manage",
    "PUT /api/v1/members/{membership_id}/roles": "org.members.manage",
    "POST /api/v1/members/{membership_id}:suspend": "org.members.manage",
    "POST /api/v1/members/{membership_id}:reactivate": "org.members.manage",
    "DELETE /api/v1/members/{membership_id}": "org.members.manage",
    "GET /api/v1/member-invitations": "org.members.manage",
    "POST /api/v1/member-invitations": "org.members.manage",
    "POST /api/v1/member-invitations/{invitation_id}:revoke": "org.members.manage",
    "GET /api/v1/candidates": "candidates.read",
    "POST /api/v1/candidates": "candidates.write",
    "GET /api/v1/candidates/{candidate_id}": "candidates.read",
    "PATCH /api/v1/candidates/{candidate_id}": "candidates.write",
    "POST /api/v1/candidates/{candidate_id}:withdraw": "candidates.write",
    "POST /api/v1/candidates/{candidate_id}:archive": "candidates.write",
    "GET /api/v1/positions": "candidates.read",
    "POST /api/v1/positions": "candidates.write",
    "GET /api/v1/teams": "org.teams.manage",
    "POST /api/v1/teams": "org.teams.manage",
    "GET /api/v1/teams/{team_id}": "org.teams.manage",
    "POST /api/v1/teams/{team_id}/members": "org.teams.manage",
}


def _api_routes() -> list[APIRoute]:
    found: list[APIRoute] = []
    for route in app.routes:
        if isinstance(route, APIRoute):
            found.append(route)
        original = getattr(route, "original_router", None)
        if original is not None:
            found.extend(item for item in original.routes if isinstance(item, APIRoute))
    return found


def _routes() -> dict[str, list]:
    routes = {}
    for route in _api_routes():
        for method in route.methods - {"HEAD", "OPTIONS"}:
            routes[f"{method} {route.path}"] = declared_access(route.dependant)
    return routes


def test_every_route_declares_exactly_one_access() -> None:
    missing = [name for name, access in _routes().items() if len(access) != 1]
    assert missing == [], f"routes without exactly one public()/signed_in()/requires() declaration: {missing}"


def test_route_access_matches_the_reviewed_table() -> None:
    actual = {name: access[0].describe() for name, access in _routes().items()}
    assert actual == EXPECTED_ROUTES


def test_signed_in_routes_are_the_session_routes() -> None:
    """A new signed_in route must be added here and to the integration matrix in the same change."""
    signed = {name for name, access in EXPECTED_ROUTES.items() if access == "signed_in"}
    assert signed == {
        "POST /api/v1/auth/logout",
        "GET /api/v1/me",
        "POST /api/v1/me/organization",
        "GET /api/v1/organizations/{organization_id}",
        "GET /api/v1/members",
    }


def test_public_routes_say_why() -> None:
    for name, access in _routes().items():
        if access[0].kind == "public":
            assert access[0].reason, name


def test_declarations_name_only_catalog_permissions() -> None:
    with pytest.raises(ValueError, match="unknown permission"):
        requires("challenges.delete_everything")
    with pytest.raises(ValueError):
        requires()


def _srs_table() -> dict[str, dict[str, str]]:
    text = SRS.read_text(encoding="utf-8")
    section = text[text.index("### 4.3 Permission catalog") :]
    lines = [line for line in section.splitlines() if line.startswith("| ")]
    header = [cell.strip() for cell in lines[0].strip("|").split("|")]
    assert header[0] == "Permission" and header[1:] == list(COLUMNS), header
    table: dict[str, dict[str, str]] = {}
    for line in lines[2:]:
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        match = re.fullmatch(r"`([a-z_.]+)`", cells[0])
        if not match:
            break
        table[match.group(1)] = dict(zip(COLUMNS.values(), cells[1:], strict=True))
    return table


def _granted(role: str) -> set[str]:
    return set(PLATFORM_ADMINISTRATOR_PERMISSIONS) if role == "platform_administrator" else ROLE_PERMISSIONS[role]


def test_catalog_lists_the_same_permissions_as_the_srs() -> None:
    assert set(_srs_table()) == set(PERMISSIONS)


def test_seven_system_roles() -> None:
    assert set(ROLE_PERMISSIONS) | {"platform_administrator"} == set(COLUMNS.values())


@pytest.mark.parametrize("role", list(COLUMNS.values()))
def test_role_grants_match_the_srs(role: str) -> None:
    """`yes` grants. Blank and `break-glass` do not (break-glass is E2-06). A scoped cell is either
    granted with the scope named in SCOPED_GRANTS or left out with the reason in SCOPED_NOT_GRANTED."""
    granted = _granted(role)
    for permission, cells in _srs_table().items():
        cell = cells[role]
        if cell == "yes" or cell.startswith("yes,"):
            assert permission in granted, f"{role} should hold {permission} ({cell})"
        elif cell in ("", "break-glass"):
            assert permission not in granted, f"{role} must not hold {permission} ({cell or 'blank'})"
        else:
            scoped = permission in SCOPED_GRANTS.get(role, {})
            excluded = permission in SCOPED_NOT_GRANTED.get(role, {})
            assert scoped != excluded, f"{role} {permission} is scoped ({cell}); record it in exactly one of SCOPED_GRANTS or SCOPED_NOT_GRANTED"
            assert (permission in granted) == scoped, f"{role} {permission}: grant does not match its scoped record"


def test_auditor_cannot_reach_submissions_solutions_or_candidates() -> None:
    assert ROLE_PERMISSIONS["auditor"] == {"org.audit.read"}


def test_recruiter_has_no_solution_access() -> None:
    assert "challenges.solutions.read" not in ROLE_PERMISSIONS["recruiter"]


def test_platform_administrator_holds_no_organization_permission() -> None:
    assert all(permission.startswith("platform.") for permission in PLATFORM_ADMINISTRATOR_PERMISSIONS)


def _principal(permissions: set[str], *, organization: bool = True, candidate: bool = False) -> dict:
    return {"organization_id": "o" if organization else None, "candidate_id": "c" if candidate else None, "permissions": permissions}


def test_require_any_accepts_one_of_several() -> None:
    require_any(_principal({"assessments.score"}), ("attempts.take", "assessments.score"))


def test_require_any_refuses_without_the_permission() -> None:
    with pytest.raises(PermissionDenied, match="missing permission attempts.take or assessments.score"):
        require_any(_principal({"reports.read"}), ("attempts.take", "assessments.score"))


def test_organization_permissions_need_an_active_organization() -> None:
    with pytest.raises(OrganizationRequired):
        require_any(_principal({"org.audit.read"}, organization=False), ("org.audit.read",))
    require_any(_principal({"platform.audit.read"}, organization=False), ("platform.audit.read",))
    require_any(
        _principal({"platform.organizations.manage"}, organization=False),
        ("assessments.score", "platform.organizations.manage"),
    )

"""Staff memberships and the session's active organization (US-002)."""

from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from skillforge.db import apply_context
from skillforge.errors import NotFound


def staff_memberships(session: Session, user_id: UUID) -> list[dict[str, Any]]:
    """Active staff memberships of one user, in every active organization, with role keys."""
    apply_context(session, organization_id=None, user_id=str(user_id), candidate_id=None, platform_admin=False)
    rows = session.execute(text("SELECT organization_id, slug, name, roles FROM skillforge_staff_memberships()")).mappings()
    return [dict(row) for row in rows]


def describe_membership(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "organizationId": str(row["organization_id"]),
        "slug": row["slug"],
        "name": row["name"],
        "roles": list(row["roles"]),
    }


def select_organization(session: Session, principal: dict[str, Any], organization_id: str, correlation_id: str) -> dict[str, Any]:
    """Make organization_id the session's active organization. Anything but an active staff membership is 404."""
    from skillforge.services import audit

    if principal["candidate_id"] is not None:
        raise NotFound("not found")
    try:
        wanted = UUID(str(organization_id))
    except ValueError as exc:
        raise NotFound("not found") from exc
    user_id = principal["user_id"]
    chosen = next((row for row in staff_memberships(session, user_id) if row["organization_id"] == wanted), None)
    if chosen is None:
        raise NotFound("not found")
    previous = principal["organization_id"]
    session.execute(
        text("UPDATE sessions SET organization_id = :organization_id WHERE id = :id AND revoked_at IS NULL"),
        {"organization_id": wanted, "id": principal["id"]},
    )
    apply_context(session, organization_id=str(wanted), user_id=str(user_id), candidate_id=None, platform_admin=False)
    if previous != wanted:
        # The first choice after sign-in is the login as far as the tenant is concerned. A later choice is a switch.
        # The other organization's id is not written into this organization's audit trail.
        audit(
            session,
            organization_id=wanted,
            actor_user_id=user_id,
            action="auth.login" if previous is None else "auth.organization_switched",
            resource_type="session",
            resource_id=str(user_id),
            correlation_id=correlation_id,
            metadata={"via": "organization_selection"},
        )
    return describe_membership(chosen)

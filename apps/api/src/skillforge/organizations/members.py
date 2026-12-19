"""Staff membership administration and invitation issue. Acceptance lives in identity."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from skillforge.config import get_settings
from skillforge.errors import AlreadyMember, Conflict, LastAdministrator, NotFound, SelfChange, ValidationFailed
from skillforge.ids import hash_secret, uuid7
from skillforge.permissions import ROLE_PERMISSIONS

STAFF_ROLES = frozenset(ROLE_PERMISSIONS) - {"candidate"}
INVITATION_ISSUER_PREFIX = "urn:skillforge:invitation"


def _now() -> datetime:
    return datetime.now(UTC)


def normalize_email(email: str) -> str:
    return email.strip().lower()


def validate_roles(roles: list[str]) -> list[str]:
    unique = list(dict.fromkeys(roles))
    if not unique or len(unique) > 5:
        raise ValidationFailed("roles must contain 1 to 5 staff roles")
    unknown = [role for role in unique if role not in STAFF_ROLES]
    if unknown:
        raise ValidationFailed("unknown or unassignable role")
    return unique


def invitation_status(row: dict[str, Any]) -> str:
    if row["revoked_at"] is not None:
        return "revoked"
    if row["used_at"] is not None:
        return "used"
    if row["expires_at"] <= _now():
        return "expired"
    return "pending"


def describe_invitation(row: dict[str, Any], *, accept_url: str | None = None) -> dict[str, Any]:
    body = {
        "id": str(row["id"]),
        "email": row["email"],
        "roles": list(row["roles"]),
        "invitedBy": str(row["invited_by"]),
        "expiresAt": row["expires_at"].isoformat(),
        "status": invitation_status(row),
    }
    if accept_url is not None:
        body["acceptUrl"] = accept_url
    return body


def describe_member(row: dict[str, Any], *, include_email: bool) -> dict[str, Any]:
    body = {
        "id": str(row["id"]),
        "userId": str(row["user_id"]),
        "displayName": row["display_name"],
        "roles": list(row["roles"] or []),
        "status": row["status"],
        "joinedAt": row["created_at"].isoformat(),
    }
    if include_email:
        body["email"] = row["email"]
    return body


def _member_row(session: Session, membership_id: UUID) -> dict[str, Any] | None:
    row = (
        session.execute(
            text(
                """
                SELECT m.id, m.user_id, m.status, m.created_at, u.email, u.display_name,
                       COALESCE(array_agg(r.key ORDER BY r.key) FILTER (WHERE r.key IS NOT NULL), '{}') AS roles
                FROM organization_memberships m
                JOIN users u ON u.id = m.user_id
                LEFT JOIN membership_roles mr ON mr.membership_id = m.id
                LEFT JOIN roles r ON r.id = mr.role_id
                WHERE m.id = :id
                GROUP BY m.id, m.user_id, m.status, m.created_at, u.email, u.display_name
                """
            ),
            {"id": membership_id},
        )
        .mappings()
        .first()
    )
    return dict(row) if row is not None else None


def _active_administrators(session: Session, organization_id: UUID) -> int:
    return int(
        session.execute(
            text(
                """
                SELECT count(*)
                FROM organization_memberships m
                JOIN membership_roles mr ON mr.membership_id = m.id
                JOIN roles r ON r.id = mr.role_id
                WHERE m.organization_id = :organization_id
                  AND m.status = 'active'
                  AND r.key = 'organization_administrator'
                """
            ),
            {"organization_id": organization_id},
        ).scalar_one()
    )


def _is_administrator(row: dict[str, Any]) -> bool:
    return "organization_administrator" in (row["roles"] or [])


def _replace_roles(session: Session, membership_id: UUID, organization_id: UUID, roles: list[str]) -> None:
    session.execute(text("DELETE FROM membership_roles WHERE membership_id = :id"), {"id": membership_id})
    for role in roles:
        session.execute(
            text(
                """
                INSERT INTO membership_roles (membership_id, role_id, organization_id)
                SELECT :membership_id, id, :organization_id FROM roles WHERE key = :role
                """
            ),
            {"membership_id": membership_id, "organization_id": organization_id, "role": role},
        )


def list_members(session: Session, principal: dict[str, Any], status: str | None) -> dict[str, Any]:
    if principal["candidate_id"] is not None or principal["organization_id"] is None:
        raise NotFound("not found")
    include_email = "org.members.manage" in principal["permissions"]
    rows = (
        session.execute(
            text(
                """
                SELECT m.id, m.user_id, m.status, m.created_at, u.email, u.display_name,
                       COALESCE(array_agg(r.key ORDER BY r.key) FILTER (WHERE r.key IS NOT NULL), '{}') AS roles
                FROM organization_memberships m
                JOIN users u ON u.id = m.user_id
                LEFT JOIN membership_roles mr ON mr.membership_id = m.id
                LEFT JOIN roles r ON r.id = mr.role_id AND r.key <> 'candidate'
                WHERE m.organization_id = :organization_id
                  AND (CAST(:status AS text) IS NULL OR m.status = CAST(:status AS text))
                  AND m.status <> 'removed'
                GROUP BY m.id, m.user_id, m.status, m.created_at, u.email, u.display_name
                ORDER BY u.display_name, m.id
                LIMIT 50
                """
            ),
            {"organization_id": principal["organization_id"], "status": status},
        )
        .mappings()
        .all()
    )
    staff_rows = [dict(row) for row in rows if row["roles"]]
    return {
        "data": [describe_member(row, include_email=include_email) for row in staff_rows],
        "page": {"nextCursor": None, "limit": 50},
    }


def get_member(session: Session, principal: dict[str, Any], membership_id: UUID) -> dict[str, Any]:
    from skillforge.services import require

    require(principal, "org.members.manage")
    row = _member_row(session, membership_id)
    if row is None or not row["roles"]:
        raise NotFound("not found")
    return describe_member(row, include_email=True)


def create_invitation(
    session: Session,
    principal: dict[str, Any],
    *,
    email: str,
    display_name: str | None,
    roles: list[str],
    correlation_id: str,
) -> dict[str, Any]:
    from skillforge.services import audit, require

    require(principal, "org.members.manage")
    organization_id = principal["organization_id"]
    normalized = normalize_email(email)
    assigned = validate_roles(roles)
    existing = session.execute(
        text(
            """
            SELECT 1
            FROM organization_memberships m
            JOIN users u ON u.id = m.user_id
            WHERE m.organization_id = :organization_id
              AND lower(u.email) = :email
              AND m.status = 'active'
            """
        ),
        {"organization_id": organization_id, "email": normalized},
    ).first()
    if existing is not None:
        raise AlreadyMember("already a member")
    raw = secrets.token_urlsafe(32)
    invitation_id = uuid7()
    expires = _now() + timedelta(hours=get_settings().member_invitation_ttl_hours)
    session.execute(
        text(
            """
            INSERT INTO member_invitations (
              id, organization_id, email, display_name, roles, token_hash, invited_by, expires_at
            ) VALUES (
              :id, :organization_id, :email, :display_name, :roles, :token_hash, :invited_by, :expires_at
            )
            """
        ),
        {
            "id": invitation_id,
            "organization_id": organization_id,
            "email": normalized,
            "display_name": display_name,
            "roles": assigned,
            "token_hash": hash_secret(raw),
            "invited_by": principal["user_id"],
            "expires_at": expires,
        },
    )
    audit(
        session,
        organization_id=organization_id,
        actor_user_id=principal["user_id"],
        action="member.invited",
        resource_type="member_invitation",
        resource_id=str(invitation_id),
        correlation_id=correlation_id,
        metadata={"email": normalized, "roles": assigned},
    )
    accept_url = f"{get_settings().public_app_url.rstrip('/')}/staff/invite?token={raw}"
    return {
        "id": str(invitation_id),
        "email": normalized,
        "roles": assigned,
        "expiresAt": expires.isoformat(),
        "acceptUrl": accept_url,
    }


def list_invitations(session: Session, principal: dict[str, Any], status: str | None) -> dict[str, Any]:
    from skillforge.services import require

    require(principal, "org.members.manage")
    rows = (
        session.execute(
            text(
                """
                SELECT id, email, roles, invited_by, expires_at, used_at, revoked_at
                FROM member_invitations
                WHERE organization_id = :organization_id
                ORDER BY created_at DESC
                LIMIT 50
                """
            ),
            {"organization_id": principal["organization_id"]},
        )
        .mappings()
        .all()
    )
    described = [describe_invitation(dict(row)) for row in rows]
    if status is not None:
        described = [row for row in described if row["status"] == status]
    return {"data": described, "page": {"nextCursor": None, "limit": 50}}


def revoke_invitation(session: Session, principal: dict[str, Any], invitation_id: UUID, correlation_id: str) -> None:
    from skillforge.services import audit, require

    require(principal, "org.members.manage")
    row = (
        session.execute(
            text("SELECT id, used_at, revoked_at FROM member_invitations WHERE id = :id"),
            {"id": invitation_id},
        )
        .mappings()
        .first()
    )
    if row is None:
        raise NotFound("not found")
    if row["used_at"] is not None:
        raise Conflict("invitation already used")
    if row["revoked_at"] is None:
        session.execute(
            text("UPDATE member_invitations SET revoked_at = now() WHERE id = :id AND used_at IS NULL"),
            {"id": invitation_id},
        )
        audit(
            session,
            organization_id=principal["organization_id"],
            actor_user_id=principal["user_id"],
            action="member.invitation_revoked",
            resource_type="member_invitation",
            resource_id=str(invitation_id),
            correlation_id=correlation_id,
            metadata={},
        )


def replace_roles(session: Session, principal: dict[str, Any], membership_id: UUID, roles: list[str], correlation_id: str) -> dict[str, Any]:
    from skillforge.services import audit, require

    require(principal, "org.members.manage")
    assigned = validate_roles(roles)
    row = _member_row(session, membership_id)
    if row is None or row["status"] == "removed" or not row["roles"]:
        raise NotFound("not found")
    if (
        row["status"] == "active"
        and _is_administrator(row)
        and "organization_administrator" not in assigned
        and _active_administrators(session, principal["organization_id"]) <= 1
    ):
        raise LastAdministrator("the last organization administrator cannot lose that role")
    previous = list(row["roles"])
    _replace_roles(session, membership_id, principal["organization_id"], assigned)
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action="member.roles_changed",
        resource_type="membership",
        resource_id=str(membership_id),
        correlation_id=correlation_id,
        metadata={"previous": previous, "roles": assigned},
    )
    updated = _member_row(session, membership_id)
    assert updated is not None
    return describe_member(updated, include_email=True)


def suspend_member(session: Session, principal: dict[str, Any], membership_id: UUID, correlation_id: str, reason: str | None) -> dict[str, Any]:
    from skillforge.identity import revoke_sessions
    from skillforge.services import audit, require

    require(principal, "org.members.manage")
    row = _member_row(session, membership_id)
    if row is None or not row["roles"]:
        raise NotFound("not found")
    if row["user_id"] == principal["user_id"]:
        raise SelfChange("members cannot suspend themselves")
    if row["status"] != "active":
        raise Conflict("only an active member can be suspended")
    if _is_administrator(row) and _active_administrators(session, principal["organization_id"]) <= 1:
        raise LastAdministrator("the last organization administrator cannot be suspended")
    session.execute(
        text("UPDATE organization_memberships SET status = 'suspended', updated_at = now() WHERE id = :id"),
        {"id": membership_id},
    )
    revoked = revoke_sessions(
        session,
        user_id=row["user_id"],
        organization_id=principal["organization_id"],
        reason="member_suspended",
        actor_user_id=principal["user_id"],
        correlation_id=correlation_id,
    )
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action="member.suspended",
        resource_type="membership",
        resource_id=str(membership_id),
        correlation_id=correlation_id,
        metadata={"reason": reason or "", "sessionsRevoked": revoked},
    )
    updated = _member_row(session, membership_id)
    assert updated is not None
    return describe_member(updated, include_email=True)


def reactivate_member(session: Session, principal: dict[str, Any], membership_id: UUID, correlation_id: str) -> dict[str, Any]:
    from skillforge.services import audit, require

    require(principal, "org.members.manage")
    row = _member_row(session, membership_id)
    if row is None or not row["roles"]:
        raise NotFound("not found")
    if row["status"] == "removed":
        raise Conflict("a removed member must be invited again")
    if row["status"] != "suspended":
        raise Conflict("only a suspended member can be reactivated")
    session.execute(
        text("UPDATE organization_memberships SET status = 'active', updated_at = now() WHERE id = :id"),
        {"id": membership_id},
    )
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action="member.reactivated",
        resource_type="membership",
        resource_id=str(membership_id),
        correlation_id=correlation_id,
        metadata={},
    )
    updated = _member_row(session, membership_id)
    assert updated is not None
    return describe_member(updated, include_email=True)


def remove_member(session: Session, principal: dict[str, Any], membership_id: UUID, correlation_id: str) -> None:
    from skillforge.identity import revoke_sessions
    from skillforge.services import audit, require

    require(principal, "org.members.manage")
    row = _member_row(session, membership_id)
    if row is None or not row["roles"]:
        raise NotFound("not found")
    if row["user_id"] == principal["user_id"]:
        raise SelfChange("members cannot remove themselves")
    if row["status"] == "removed":
        raise NotFound("not found")
    if row["status"] == "active" and _is_administrator(row) and _active_administrators(session, principal["organization_id"]) <= 1:
        raise LastAdministrator("the last organization administrator cannot be removed")
    session.execute(
        text("UPDATE organization_memberships SET status = 'removed', updated_at = now() WHERE id = :id"),
        {"id": membership_id},
    )
    revoke_sessions(
        session,
        user_id=row["user_id"],
        organization_id=principal["organization_id"],
        reason="member_removed",
        actor_user_id=principal["user_id"],
        correlation_id=correlation_id,
    )
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action="member.removed",
        resource_type="membership",
        resource_id=str(membership_id),
        correlation_id=correlation_id,
        metadata={},
    )


def lookup_invitation(session: Session, token: str) -> dict[str, Any] | None:
    row = (
        session.execute(
            text("SELECT * FROM skillforge_lookup_member_invitation(:token_hash)"),
            {"token_hash": hash_secret(token)},
        )
        .mappings()
        .first()
    )
    return dict(row) if row is not None else None


def invitation_is_open(row: dict[str, Any] | None) -> bool:
    return row is not None and row["used_at"] is None and row["revoked_at"] is None and row["expires_at"] > _now()

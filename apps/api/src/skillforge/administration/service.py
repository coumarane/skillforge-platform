"""Platform organization lifecycle, break-glass grants, and elevated reads."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from skillforge.db import apply_context
from skillforge.errors import NotFound, PermissionDenied, ValidationFailed
from skillforge.ids import uuid7
from skillforge.organizations.service import describe_organization
from skillforge.services import audit, require

MAX_BREAK_GLASS_MINUTES = 60


def _now() -> datetime:
    return datetime.now(UTC)


def create_organization(session: Session, principal: dict[str, Any], *, slug: str, name: str, correlation_id: str) -> dict[str, Any]:
    require(principal, "platform.organizations.manage")
    organization_id = uuid7()
    apply_context(
        session,
        organization_id=None,
        user_id=str(principal["user_id"]),
        candidate_id=None,
        platform_admin=True,
    )
    session.execute(
        text("INSERT INTO organizations (id, slug, name, status) VALUES (:id, :slug, :name, 'active')"),
        {"id": organization_id, "slug": slug, "name": name},
    )
    audit(
        session,
        organization_id=None,
        actor_user_id=principal["user_id"],
        action="organization.created",
        resource_type="organization",
        resource_id=str(organization_id),
        correlation_id=correlation_id,
        metadata={"slug": slug},
    )
    row = session.execute(text("SELECT * FROM organizations WHERE id = :id"), {"id": organization_id}).mappings().one()
    return describe_organization(dict(row))


def list_organizations(session: Session, principal: dict[str, Any]) -> dict[str, Any]:
    require(principal, "platform.organizations.manage")
    apply_context(
        session,
        organization_id=None,
        user_id=str(principal["user_id"]),
        candidate_id=None,
        platform_admin=True,
    )
    rows = session.execute(text("SELECT * FROM organizations ORDER BY created_at DESC")).mappings().all()
    return {"data": [describe_organization(dict(row)) for row in rows], "page": {"nextCursor": None, "limit": 50}}


def suspend_organization(session: Session, principal: dict[str, Any], organization_id: UUID, correlation_id: str) -> dict[str, Any]:
    from skillforge.identity import revoke_sessions

    require(principal, "platform.organizations.manage")
    apply_context(
        session,
        organization_id=str(organization_id),
        user_id=str(principal["user_id"]),
        candidate_id=None,
        platform_admin=True,
    )
    row = session.execute(text("SELECT * FROM organizations WHERE id = :id"), {"id": organization_id}).mappings().first()
    if row is None:
        raise NotFound("organization not found")
    session.execute(
        text("UPDATE organizations SET status = 'suspended', updated_at = now() WHERE id = :id"),
        {"id": organization_id},
    )
    revoke_sessions(
        session,
        user_id=None,
        organization_id=organization_id,
        reason="organization_suspended",
        actor_user_id=principal["user_id"],
        correlation_id=correlation_id,
    )
    audit(
        session,
        organization_id=None,
        actor_user_id=principal["user_id"],
        action="organization.suspended",
        resource_type="organization",
        resource_id=str(organization_id),
        correlation_id=correlation_id,
    )
    refreshed = session.execute(text("SELECT * FROM organizations WHERE id = :id"), {"id": organization_id}).mappings().one()
    return describe_organization(dict(refreshed))


def open_break_glass(
    session: Session,
    principal: dict[str, Any],
    *,
    organization_id: UUID,
    reason: str,
    duration_minutes: int,
    correlation_id: str,
) -> dict[str, Any]:
    if not principal.get("platform_admin"):
        raise PermissionDenied("missing permission platform.organizations.manage")
    if duration_minutes < 1 or duration_minutes > MAX_BREAK_GLASS_MINUTES:
        raise ValidationFailed("durationMinutes must be between 1 and 60")
    if len(reason.strip()) < 8:
        raise ValidationFailed("reason is required")
    apply_context(
        session,
        organization_id=None,
        user_id=str(principal["user_id"]),
        candidate_id=None,
        platform_admin=True,
    )
    organization = session.execute(text("SELECT id FROM organizations WHERE id = :id"), {"id": organization_id}).first()
    if organization is None:
        raise NotFound("organization not found")
    grant_id = uuid7()
    expires_at = _now() + timedelta(minutes=duration_minutes)
    session.execute(
        text(
            """
            INSERT INTO break_glass_grants (id, user_id, organization_id, reason, expires_at)
            VALUES (:id, :user_id, :organization_id, :reason, :expires_at)
            """
        ),
        {
            "id": grant_id,
            "user_id": principal["user_id"],
            "organization_id": organization_id,
            "reason": reason.strip(),
            "expires_at": expires_at,
        },
    )
    audit(
        session,
        organization_id=None,
        actor_user_id=principal["user_id"],
        action="break_glass.opened",
        resource_type="break_glass_grant",
        resource_id=str(grant_id),
        correlation_id=correlation_id,
        metadata={"organizationId": str(organization_id), "reason": reason.strip(), "durationMinutes": duration_minutes},
    )
    return {"id": str(grant_id), "organizationId": str(organization_id), "expiresAt": expires_at.isoformat()}


def _active_grant(session: Session, user_id: UUID, organization_id: UUID) -> dict[str, Any] | None:
    row = (
        session.execute(
            text(
                """
                SELECT * FROM break_glass_grants
                WHERE user_id = :user_id
                  AND organization_id = :organization_id
                  AND revoked_at IS NULL
                  AND expires_at > now()
                ORDER BY expires_at DESC
                LIMIT 1
                """
            ),
            {"user_id": user_id, "organization_id": organization_id},
        )
        .mappings()
        .first()
    )
    return dict(row) if row is not None else None


def read_submissions(session: Session, principal: dict[str, Any], attempt_id: UUID, correlation_id: str) -> dict[str, Any]:
    staff_score = "assessments.score" in principal["permissions"] and principal["organization_id"] is not None
    if staff_score:
        attempt = session.execute(text("SELECT * FROM attempts WHERE id = :id"), {"id": attempt_id}).mappings().first()
        if attempt is None:
            raise NotFound("attempt not found")
        rows = (
            session.execute(
                text(
                    """
                SELECT submissions.* FROM submissions
                JOIN attempt_items ON attempt_items.id = submissions.attempt_item_id
                WHERE attempt_items.attempt_id = :attempt_id
                ORDER BY attempt_items.position
                """
                ),
                {"attempt_id": attempt_id},
            )
            .mappings()
            .all()
        )
        return {"attemptId": str(attempt_id), "data": [{"itemId": str(row["attempt_item_id"]), "payload": row["payload"]} for row in rows]}

    if not principal.get("platform_admin"):
        raise PermissionDenied("missing permission assessments.score")

    organization_id = session.execute(
        text("SELECT skillforge_lookup_attempt_organization(:attempt_id)"),
        {"attempt_id": attempt_id},
    ).scalar()
    if organization_id is None:
        raise NotFound("attempt not found")
    grant = _active_grant(session, principal["user_id"], organization_id)
    if grant is None:
        audit(
            session,
            organization_id=None,
            actor_user_id=principal["user_id"],
            action="authz.break_glass_required",
            resource_type="attempt",
            resource_id=str(attempt_id),
            correlation_id=correlation_id,
        )
        session.commit()
        raise PermissionDenied("break-glass grant required")
    apply_context(
        session,
        organization_id=str(organization_id),
        user_id=str(principal["user_id"]),
        candidate_id=None,
        platform_admin=True,
        break_glass=True,
    )
    rows = (
        session.execute(
            text(
                """
            SELECT submissions.* FROM submissions
            JOIN attempt_items ON attempt_items.id = submissions.attempt_item_id
            WHERE attempt_items.attempt_id = :attempt_id
            ORDER BY attempt_items.position
            """
            ),
            {"attempt_id": attempt_id},
        )
        .mappings()
        .all()
    )
    audit(
        session,
        organization_id=None,
        actor_user_id=principal["user_id"],
        action="break_glass.submission_read",
        resource_type="attempt",
        resource_id=str(attempt_id),
        correlation_id=correlation_id,
        metadata={"grantId": str(grant["id"])},
    )
    return {"attemptId": str(attempt_id), "data": [{"itemId": str(row["attempt_item_id"]), "payload": row["payload"]} for row in rows]}


def list_platform_audit(session: Session, principal: dict[str, Any], *, limit: int, cursor: str | None) -> dict[str, Any]:
    require(principal, "platform.audit.read")
    apply_context(
        session,
        organization_id=None,
        user_id=str(principal["user_id"]),
        candidate_id=None,
        platform_admin=True,
    )
    params: dict[str, Any] = {"limit": limit + 1, "cursor_seq": None}
    if cursor:
        try:
            params["cursor_seq"] = int(cursor)
        except ValueError as exc:
            raise ValidationFailed("cursor is invalid") from exc
    rows = (
        session.execute(
            text(
                """
                SELECT event.*, actor.display_name
                FROM audit_events AS event
                LEFT JOIN users AS actor ON actor.id = event.actor_user_id
                WHERE event.organization_id IS NULL
                  AND (CAST(:cursor_seq AS bigint) IS NULL OR event.seq < CAST(:cursor_seq AS bigint))
                ORDER BY event.seq DESC
                LIMIT :limit
                """
            ),
            params,
        )
        .mappings()
        .all()
    )
    page = [dict(row) for row in rows[:limit]]
    next_cursor = str(page[-1]["seq"]) if len(rows) > limit else None
    return {
        "data": [
            {
                "id": str(row["id"]),
                "seq": int(row["seq"]),
                "occurredAt": row["occurred_at"].isoformat(),
                "actor": {"userId": str(row["actor_user_id"]) if row["actor_user_id"] else None, "displayName": row["display_name"]},
                "action": row["action"],
                "resourceType": row["resource_type"],
                "resourceId": row["resource_id"],
                "correlationId": row["correlation_id"],
                "metadata": row["metadata"] or {},
            }
            for row in page
        ],
        "page": {"nextCursor": next_cursor, "limit": limit},
    }

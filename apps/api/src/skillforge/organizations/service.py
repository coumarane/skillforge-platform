"""Staff memberships, the session's active organization, and organization settings."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from skillforge.db import apply_context
from skillforge.errors import Conflict, NotFound, PermissionDenied, ValidationFailed
from skillforge.schemas import PatchOrganizationRequest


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


def _settings_document(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    if isinstance(value, str) and value:
        decoded = json.loads(value)
        return decoded if isinstance(decoded, dict) else {}
    return {}


def privacy_fields(settings: Any) -> tuple[str, str]:
    """Read the recorded notice URL and staff-only purpose note. Empty values are allowed."""
    document = _settings_document(settings)
    url = document.get("privacyNoticeUrl", document.get("privacy_notice_url", ""))
    note = document.get("lawfulBasisNote", document.get("lawful_basis_note", ""))
    return (str(url) if url else "", str(note) if note else "")


def describe_organization(row: dict[str, Any]) -> dict[str, Any]:
    branding = row["branding"] if isinstance(row["branding"], dict) else {}
    quotas = row["quotas"] if isinstance(row["quotas"], dict) else {}
    privacy_notice_url, lawful_basis_note = privacy_fields(row.get("settings"))
    return {
        "id": str(row["id"]),
        "slug": row["slug"],
        "name": row["name"],
        "status": row["status"],
        "region": row["region"],
        "retentionDays": row["retention_days"],
        "retentionAutoDelete": bool(row["retention_auto_delete"]),
        "invitationTtlHours": row["invitation_ttl_hours"],
        "branding": branding,
        "quotas": quotas,
        "privacyNoticeUrl": privacy_notice_url,
        "lawfulBasisNote": lawful_basis_note,
        "version": row["version"],
    }


def _organization_row(session: Session, organization_id: UUID) -> dict[str, Any] | None:
    row = (
        session.execute(
            text(
                """
            SELECT id, slug, name, status, region, retention_days, retention_auto_delete, invitation_ttl_hours,
                   branding, quotas, settings, version
            FROM organizations
            WHERE id = :id
            """
            ),
            {"id": organization_id},
        )
        .mappings()
        .first()
    )
    return dict(row) if row is not None else None


def get_organization(session: Session, principal: dict[str, Any], organization_id: UUID) -> dict[str, Any]:
    """A staff member reads the active organization. A platform administrator may read any organization."""
    if principal["candidate_id"] is not None:
        raise NotFound("not found")
    platform_manage = bool(principal.get("platform_admin")) and "platform.organizations.manage" in principal["permissions"]
    if not platform_manage:
        if principal["organization_id"] is None or principal["organization_id"] != organization_id:
            raise NotFound("not found")
    row = _organization_row(session, organization_id)
    if row is None:
        raise NotFound("not found")
    return describe_organization(row)


def suspend_organization(
    session: Session,
    principal: dict[str, Any],
    organization_id: UUID,
    correlation_id: str,
) -> dict[str, Any]:
    """Suspend an organization, revoke its sessions, and keep the audit trail."""
    from skillforge.identity import revoke_sessions
    from skillforge.services import audit, require, require_recent_authentication

    require(principal, "platform.organizations.manage")
    if not principal.get("platform_admin"):
        raise PermissionDenied("missing permission platform.organizations.manage")
    require_recent_authentication(principal)
    apply_context(
        session,
        organization_id=str(organization_id),
        user_id=str(principal["user_id"]),
        candidate_id=None,
        platform_admin=True,
    )
    row = _organization_row(session, organization_id)
    if row is None:
        raise NotFound("not found")
    if row["status"] == "suspended":
        raise Conflict("organization is already suspended")
    if row["status"] != "active":
        raise Conflict("only an active organization can be suspended")
    session.execute(
        text("UPDATE organizations SET status = 'suspended', updated_at = now(), version = version + 1 WHERE id = :id"),
        {"id": organization_id},
    )
    revoked = revoke_sessions(
        session,
        user_id=None,
        organization_id=organization_id,
        reason="organization_suspended",
        actor_user_id=principal["user_id"],
        correlation_id=correlation_id,
    )
    audit(
        session,
        organization_id=organization_id,
        actor_user_id=principal["user_id"],
        action="organization.suspended",
        resource_type="organization",
        resource_id=str(organization_id),
        correlation_id=correlation_id,
        metadata={"sessionsRevoked": revoked},
    )
    updated = _organization_row(session, organization_id)
    if updated is None:
        raise NotFound("not found")
    return describe_organization(updated)


def update_organization(
    session: Session,
    principal: dict[str, Any],
    organization_id: UUID,
    body: PatchOrganizationRequest,
    correlation_id: str,
) -> dict[str, Any]:
    from skillforge.services import audit, require

    require(principal, "org.settings.manage")
    changed = body.model_fields_set - {"version"}
    if changed & {"retention_days", "retention_auto_delete"}:
        require(principal, "org.retention.manage")
    if "retention_auto_delete" in changed and body.retention_auto_delete is None:
        raise ValidationFailed("retentionAutoDelete cannot be cleared")
    if principal["organization_id"] != organization_id:
        raise NotFound("not found")
    current = _organization_row(session, organization_id)
    if current is None:
        raise NotFound("not found")
    if current["version"] != body.version:
        raise Conflict("organization version is stale")

    region = current["region"] if "region" not in changed else body.region
    retention_days = current["retention_days"] if "retention_days" not in changed else body.retention_days
    auto_delete = bool(current["retention_auto_delete"]) if "retention_auto_delete" not in changed else bool(body.retention_auto_delete)
    if auto_delete and not current["retention_auto_delete"] and (body.retention_days is None or "retention_days" not in changed):
        # Owner decision 2026-12-20: deletion is irreversible, so turning it on needs a period in the same request.
        raise ValidationFailed("retentionDays is required in the request that activates automatic deletion")
    if auto_delete and retention_days is None:
        raise ValidationFailed("retentionDays cannot be cleared while automatic deletion is active")
    invitation_ttl_hours = current["invitation_ttl_hours"] if "invitation_ttl_hours" not in changed else body.invitation_ttl_hours
    quotas = current["quotas"] if "quotas" not in changed else (body.quotas.model_dump(mode="json", by_alias=True, exclude_none=True) if body.quotas else {})
    branding = current["branding"] if "branding" not in changed else (body.branding.model_dump(mode="json", by_alias=True) if body.branding else {})
    settings = dict(_settings_document(current.get("settings")))
    if "privacy_notice_url" in changed:
        settings["privacyNoticeUrl"] = body.privacy_notice_url or ""
        settings.pop("privacy_notice_url", None)
    if "lawful_basis_note" in changed:
        settings["lawfulBasisNote"] = body.lawful_basis_note or ""
        settings.pop("lawful_basis_note", None)
    updated = (
        session.execute(
            text(
                """
            UPDATE organizations
            SET region = :region,
                retention_days = :retention_days,
                retention_auto_delete = :retention_auto_delete,
                invitation_ttl_hours = :invitation_ttl_hours,
                quotas = CAST(:quotas AS jsonb),
                branding = CAST(:branding AS jsonb),
                settings = CAST(:settings AS jsonb),
                version = version + 1,
                updated_at = now()
            WHERE id = :id AND version = :version
            RETURNING id, slug, name, status, region, retention_days, retention_auto_delete, invitation_ttl_hours,
                      branding, quotas, settings, version
            """
            ),
            {
                "id": organization_id,
                "version": body.version,
                "region": region,
                "retention_days": retention_days,
                "retention_auto_delete": auto_delete,
                "invitation_ttl_hours": invitation_ttl_hours,
                "quotas": json.dumps(quotas),
                "branding": json.dumps(branding),
                "settings": json.dumps(settings),
            },
        )
        .mappings()
        .first()
    )
    if updated is None:
        raise Conflict("organization version is stale")
    audit(
        session,
        organization_id=organization_id,
        actor_user_id=principal["user_id"],
        action="organization.settings_updated",
        resource_type="organization",
        resource_id=str(organization_id),
        correlation_id=correlation_id,
        metadata={"fields": sorted(changed)},
    )
    if (retention_days, auto_delete) != (current["retention_days"], bool(current["retention_auto_delete"])):
        audit(
            session,
            organization_id=organization_id,
            actor_user_id=principal["user_id"],
            action="organization.retention_changed",
            resource_type="organization",
            resource_id=str(organization_id),
            correlation_id=correlation_id,
            metadata={
                "autoDelete": auto_delete,
                "retentionDays": retention_days,
                "previousAutoDelete": bool(current["retention_auto_delete"]),
                "previousRetentionDays": current["retention_days"],
            },
        )
    return describe_organization(dict(updated))


def set_legal_hold(
    session: Session,
    principal: dict[str, Any],
    candidate_id: UUID,
    held: bool,
    correlation_id: str,
) -> dict[str, Any]:
    from skillforge.services import audit, require

    require(principal, "candidates.delete")
    if principal["candidate_id"] is not None:
        raise NotFound("not found")
    candidate = (
        session.execute(
            text("SELECT id, organization_id, legal_hold FROM candidates WHERE id = :id"),
            {"id": candidate_id},
        )
        .mappings()
        .first()
    )
    if candidate is None:
        raise NotFound("not found")
    session.execute(
        text("UPDATE candidates SET legal_hold = :held, updated_at = now() WHERE id = :id"),
        {"held": held, "id": candidate_id},
    )
    audit(
        session,
        organization_id=candidate["organization_id"],
        actor_user_id=principal["user_id"],
        action="candidate.legal_hold_set" if held else "candidate.legal_hold_released",
        resource_type="candidate",
        resource_id=str(candidate_id),
        correlation_id=correlation_id,
        metadata={"legalHold": held},
    )
    return {"candidateId": str(candidate_id), "legalHold": held}

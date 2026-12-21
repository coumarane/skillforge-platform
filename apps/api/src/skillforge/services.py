"""Application services. SQL stays parameterized. Tenant context is explicit."""

from __future__ import annotations

import csv
import io
import json
import re
import secrets
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from skillforge.challenges.markup import reject_html
from skillforge.challenges.types import get as challenge_type
from skillforge.challenges.types import public_projection
from skillforge.config import get_settings
from skillforge.db import apply_context, session_factory
from skillforge.errors import (
    Conflict,
    DeadlinePassed,
    ManualScoreMissing,
    NotFound,
    OrganizationRequired,
    PermissionDenied,
    ReauthenticationRequired,
    SkillForgeError,
    Unauthenticated,
    ValidationFailed,
)
from skillforge.evaluation.service import trusted_submission
from skillforge.evaluation.strategies import get as scoring_strategy
from skillforge.ids import canonical_hash, hash_secret, uuid7
from skillforge.logic import (
    transition_workspace,
    validate_workspace_spec,
)
from skillforge.notifications.crypto import encrypt_token
from skillforge.organizations.service import privacy_fields
from skillforge.permissions import PERMISSIONS, PLATFORM_ADMINISTRATOR_PERMISSIONS, ROLE_PERMISSIONS

INVITATION_ISSUER = "urn:skillforge:invitation"


def _now() -> datetime:
    return datetime.now(UTC)


def _one(session: Session, sql: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
    row = session.execute(text(sql), params or {}).mappings().first()
    return dict(row) if row else None


def _all(session: Session, sql: str, params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    return [dict(row) for row in session.execute(text(sql), params or {}).mappings().all()]


def audit(
    session: Session,
    *,
    organization_id: UUID | None,
    actor_user_id: UUID | None,
    action: str,
    resource_type: str,
    resource_id: str,
    correlation_id: str,
    metadata: dict[str, Any] | None = None,
) -> None:
    from skillforge.audit.service import audit as write_audit

    write_audit(
        session,
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        correlation_id=correlation_id,
        metadata=metadata,
    )


LOCAL_ISSUER = "https://local.skillforge"
STAFF_ACCOUNTS = {
    "admin@acme.test": ("Ada Admin", "organization_administrator", True),
    "author@acme.test": ("Grace Author", "challenge_author", False),
    "recruiter@acme.test": ("Rick Recruiter", "recruiter", False),
    "interviewer@acme.test": ("Ivy Interviewer", "interviewer", False),
    "auditor@acme.test": ("Aud Auditor", "auditor", False),
}
PLATFORM_ACCOUNT = ("platform@skillforge.test", "Pat Platform")


def seed(
    session: Session,
    identities: dict[str, tuple[str, str]] | None = None,
    administrators: Sequence[tuple[str, str]] = (),
) -> dict[str, Any]:
    """Seed the demo organization. identities maps email -> (issuer, subject) from the IdP.

    administrators are extra local (email, display name) accounts (issue #259), each made Organization Administrator in the demo
    organization. Each must have an identity, so an unlinked address never gets a placeholder subject.
    """
    missing = [email for email, _ in administrators if email not in (identities or {})]
    if missing:
        raise ValueError("every extra administrator needs an identity from the identity provider")
    apply_context(session, organization_id=None, user_id=None, candidate_id=None, platform_admin=True)
    for key, description in PERMISSIONS.items():
        session.execute(
            text("INSERT INTO permissions (key, description) VALUES (:key, :description) ON CONFLICT DO NOTHING"),
            {"key": key, "description": description},
        )
    role_ids: dict[str, UUID] = {}
    for role_key in ROLE_PERMISSIONS:
        role_id = uuid7()
        session.execute(
            text(
                """
                INSERT INTO roles (id, key, scope)
                VALUES (:id, :key, 'organization')
                ON CONFLICT (key) DO NOTHING
                """
            ),
            {"id": role_id, "key": role_key},
        )
        stored = session.execute(text("SELECT id FROM roles WHERE key = :key"), {"key": role_key}).scalar_one()
        role_ids[role_key] = stored
        for permission in ROLE_PERMISSIONS[role_key]:
            session.execute(
                text(
                    """
                    INSERT INTO role_permissions (role_id, permission_key)
                    VALUES (:role_id, :permission_key)
                    ON CONFLICT DO NOTHING
                    """
                ),
                {"role_id": stored, "permission_key": permission},
            )

    org_id = uuid7()
    session.execute(
        text(
            """
            INSERT INTO organizations (id, slug, name, status, settings)
            VALUES (:id, 'acme', 'Acme Engineering', 'active', CAST(:settings AS jsonb))
            ON CONFLICT (slug) DO NOTHING
            """
        ),
        {"id": org_id, "settings": json.dumps({"privacyNoticeUrl": "https://example.test/privacy"})},
    )
    org = _one(session, "SELECT id FROM organizations WHERE slug = 'acme'")
    assert org is not None
    organization_id = org["id"]
    apply_context(
        session,
        organization_id=str(organization_id),
        user_id=None,
        candidate_id=None,
        platform_admin=True,
    )
    people = dict(STAFF_ACCOUNTS)
    for email, display_name in administrators:
        people.setdefault(email, (display_name, "organization_administrator", False))
    user_ids: dict[str, UUID] = {}
    for email, (name, role_key, is_platform) in people.items():
        user_id = uuid7()
        issuer, subject = (identities or {}).get(email, (LOCAL_ISSUER, email))
        session.execute(
            text(
                """
                INSERT INTO users (id, issuer, subject, email, display_name)
                VALUES (:id, :issuer, :subject, :email, :name)
                ON CONFLICT (issuer, subject) DO NOTHING
                """
            ),
            {"id": user_id, "issuer": issuer, "subject": subject, "email": email, "name": name},
        )
        stored = session.execute(
            text("SELECT id FROM users WHERE issuer = :issuer AND subject = :subject"),
            {"issuer": issuer, "subject": subject},
        ).scalar_one()
        user_ids[email] = stored
        if is_platform:
            session.execute(
                text("INSERT INTO platform_administrators (user_id) VALUES (:user_id) ON CONFLICT DO NOTHING"),
                {"user_id": stored},
            )
        membership_id = uuid7()
        session.execute(
            text(
                """
                INSERT INTO organization_memberships (id, organization_id, user_id, status)
                VALUES (:id, :organization_id, :user_id, 'active')
                ON CONFLICT DO NOTHING
                """
            ),
            {"id": membership_id, "organization_id": organization_id, "user_id": stored},
        )
        membership = session.execute(
            text(
                """
                SELECT id FROM organization_memberships
                WHERE organization_id = :organization_id AND user_id = :user_id
                """
            ),
            {"organization_id": organization_id, "user_id": stored},
        ).scalar_one()
        session.execute(
            text(
                """
                INSERT INTO membership_roles (membership_id, role_id, organization_id)
                VALUES (:membership_id, :role_id, :organization_id)
                ON CONFLICT DO NOTHING
                """
            ),
            {
                "membership_id": membership,
                "role_id": role_ids[role_key],
                "organization_id": organization_id,
            },
        )
    platform_email, platform_name = PLATFORM_ACCOUNT
    platform_id = uuid7()
    issuer, subject = (identities or {}).get(platform_email, (LOCAL_ISSUER, platform_email))
    session.execute(
        text(
            """
            INSERT INTO users (id, issuer, subject, email, display_name)
            VALUES (:id, :issuer, :subject, :email, :name)
            ON CONFLICT (issuer, subject) DO NOTHING
            """
        ),
        {"id": platform_id, "issuer": issuer, "subject": subject, "email": platform_email, "name": platform_name},
    )
    stored_platform = session.execute(
        text("SELECT id FROM users WHERE issuer = :issuer AND subject = :subject"),
        {"issuer": issuer, "subject": subject},
    ).scalar_one()
    session.execute(
        text("INSERT INTO platform_administrators (user_id) VALUES (:user_id) ON CONFLICT DO NOTHING"),
        {"user_id": stored_platform},
    )
    user_ids[platform_email] = stored_platform
    return {"organizationId": str(organization_id), "users": {key: str(value) for key, value in user_ids.items()}}


# Local demo only: a second organization so the organization picker has something to show.
# admin@acme.test is an Organization Administrator in Acme and an Interviewer in Globex (US-002).
SECOND_ORGANIZATION = ("globex", "Globex Research", {"admin@acme.test": "interviewer"})


def seed_second_organization(session: Session, user_ids: dict[str, str]) -> UUID:
    slug, name, members = SECOND_ORGANIZATION
    apply_context(session, organization_id=None, user_id=None, candidate_id=None, platform_admin=True)
    session.execute(
        text("INSERT INTO organizations (id, slug, name, status) VALUES (:id, :slug, :name, 'active') ON CONFLICT (slug) DO NOTHING"),
        {"id": uuid7(), "slug": slug, "name": name},
    )
    organization_id = session.execute(text("SELECT id FROM organizations WHERE slug = :slug"), {"slug": slug}).scalar_one()
    apply_context(session, organization_id=str(organization_id), user_id=None, candidate_id=None, platform_admin=True)
    for email, role_key in members.items():
        session.execute(
            text(
                """
                INSERT INTO organization_memberships (id, organization_id, user_id, status)
                VALUES (:id, :organization_id, :user_id, 'active')
                ON CONFLICT DO NOTHING
                """
            ),
            {"id": uuid7(), "organization_id": organization_id, "user_id": UUID(user_ids[email])},
        )
        session.execute(
            text(
                """
                INSERT INTO membership_roles (membership_id, role_id, organization_id)
                SELECT m.id, r.id, m.organization_id
                FROM organization_memberships m, roles r
                WHERE m.organization_id = :organization_id AND m.user_id = :user_id AND r.key = :role_key
                ON CONFLICT DO NOTHING
                """
            ),
            {"organization_id": organization_id, "user_id": UUID(user_ids[email]), "role_key": role_key},
        )
    return organization_id


def _permissions(session: Session, user_id: UUID, organization_id: UUID | None) -> set[str]:
    if organization_id is None:
        return set()
    rows = session.execute(
        text(
            """
            SELECT rp.permission_key
            FROM organization_memberships m
            JOIN membership_roles mr ON mr.membership_id = m.id
            JOIN role_permissions rp ON rp.role_id = mr.role_id
            WHERE m.user_id = :user_id
              AND m.organization_id = :organization_id
              AND m.status = 'active'
            """
        ),
        {"user_id": user_id, "organization_id": organization_id},
    ).scalars()
    return set(rows)


def load_principal(session: Session, token: str) -> dict[str, Any]:
    hashed = hash_secret(token)
    row = _one(
        session,
        """
        SELECT * FROM sessions
        WHERE token_hash = :token_hash AND revoked_at IS NULL AND expires_at > now()
        """,
        {"token_hash": hashed},
    )
    if row is None:
        raise Unauthenticated("session is missing or expired")
    apply_context(
        session,
        organization_id=str(row["organization_id"]) if row["organization_id"] else None,
        user_id=str(row["user_id"]),
        candidate_id=str(row["candidate_id"]) if row["candidate_id"] else None,
        platform_admin=False,
    )
    platform = session.execute(
        text("SELECT 1 FROM platform_administrators WHERE user_id = :user_id"),
        {"user_id": row["user_id"]},
    ).first()
    if row["organization_id"] is not None:
        organization_status = session.execute(
            text("SELECT skillforge_organization_status(:id)"),
            {"id": row["organization_id"]},
        ).scalar()
        if organization_status != "active":
            session.execute(
                text("UPDATE sessions SET revoked_at = now() WHERE id = :id AND revoked_at IS NULL"),
                {"id": row["id"]},
            )
            session.commit()
            raise Unauthenticated("session is missing or expired")
    if row["candidate_id"] is None and row["organization_id"] is not None:
        membership = session.execute(
            text(
                """
                SELECT status FROM organization_memberships
                WHERE user_id = :user_id AND organization_id = :organization_id
                """
            ),
            {"user_id": row["user_id"], "organization_id": row["organization_id"]},
        ).scalar()
        if membership != "active":
            session.execute(
                text("UPDATE sessions SET revoked_at = now() WHERE id = :id AND revoked_at IS NULL"),
                {"id": row["id"]},
            )
            session.commit()
            raise Unauthenticated("session is missing or expired")
    permissions = _permissions(session, row["user_id"], row["organization_id"])
    if row["candidate_id"] is not None:
        permissions |= ROLE_PERMISSIONS["candidate"]
    # Platform power needs a session whose sign-in proved a second factor (S3), within the platform session
    # limits (issue #246).
    platform = platform if row.get("mfa") else None
    row["recent_authentication"] = False
    if platform and row["candidate_id"] is None:
        lapse = _platform_lapse(row)
        if lapse == "not_granted":
            # Issued without platform permissions: the sign-in was too old, or predates these limits.
            platform = None
        elif lapse is not None:
            _end_platform_access(session, row, lapse)
            platform = None
        else:
            # Activity keeps the platform session alive up to its deadline; one write per 30 seconds at most.
            session.execute(
                text("UPDATE sessions SET last_seen_at = now() WHERE id = :id AND last_seen_at < now() - interval '30 seconds'"),
                {"id": row["id"]},
            )
            recent = timedelta(minutes=get_settings().platform_recent_mfa_minutes)
            row["recent_authentication"] = row["auth_time"] is not None and row["auth_time"] > _now() - recent
    if platform and row["candidate_id"] is None:
        permissions |= PLATFORM_ADMINISTRATOR_PERMISSIONS
        apply_context(
            session,
            organization_id=str(row["organization_id"]) if row["organization_id"] else None,
            user_id=str(row["user_id"]),
            candidate_id=None,
            platform_admin=True,
        )
    row["permissions"] = permissions
    row["platform_admin"] = bool(platform) and row["candidate_id"] is None
    return row


def _platform_lapse(row: dict[str, Any]) -> str | None:
    """Why a second-factor session of a platform administrator no longer carries platform permissions, if it does not."""
    now = _now()
    if row["platform_expires_at"] is None:
        return "not_granted"
    if row["platform_expires_at"] <= now:
        return "max_age"
    if row["last_seen_at"] <= now - timedelta(minutes=get_settings().platform_session_idle_minutes):
        return "idle"
    return None


def _end_platform_access(session: Session, row: dict[str, Any], reason: str) -> None:
    """Withdraw platform permissions for good. A session with no organization has nothing else, so it ends too.

    Clearing the deadline makes the end permanent for this session and writes it to the platform audit trail once.
    Coming back needs a fresh second-factor sign-in.
    """
    ended = session.execute(
        text(
            """
            UPDATE sessions SET platform_expires_at = NULL
            WHERE id = :id AND platform_expires_at IS NOT NULL
            RETURNING id
            """
        ),
        {"id": row["id"]},
    ).first()
    if ended is not None:
        apply_context(session, organization_id=None, user_id=str(row["user_id"]), candidate_id=None, platform_admin=True)
        audit(
            session,
            organization_id=None,
            actor_user_id=row["user_id"],
            action="auth.platform_access_ended",
            resource_type="session",
            resource_id=str(row["user_id"]),
            correlation_id=str(uuid7()),
            metadata={"reason": reason},
        )
    if row["organization_id"] is None:
        session.execute(
            text("UPDATE sessions SET revoked_at = now() WHERE id = :id AND revoked_at IS NULL"),
            {"id": row["id"]},
        )
        session.commit()
        raise Unauthenticated("session is missing or expired")
    session.commit()
    apply_context(
        session,
        organization_id=str(row["organization_id"]),
        user_id=str(row["user_id"]),
        candidate_id=None,
        platform_admin=False,
    )


def require_recent_authentication(principal: dict[str, Any]) -> None:
    """Sensitive platform operations need a second-factor sign-in within PLATFORM_RECENT_MFA_MINUTES (issue #246)."""
    if not principal.get("platform_admin"):
        raise PermissionDenied("missing permission platform.organizations.manage")
    if not principal.get("recent_authentication"):
        raise ReauthenticationRequired("sign in again with a second factor: /api/v1/auth/login?reauthenticate=true")


def issue_session(
    session: Session,
    *,
    user_id: UUID,
    organization_id: UUID | None,
    candidate_id: UUID | None,
    mfa: bool = False,
    auth_time: datetime | None = None,
    platform_expires_at: datetime | None = None,
) -> dict[str, str]:
    raw = secrets.token_urlsafe(32)
    csrf = secrets.token_urlsafe(24)
    expires_at = _now() + timedelta(hours=get_settings().session_ttl_hours)
    session.execute(
        text(
            """
            INSERT INTO sessions (
              id, user_id, organization_id, candidate_id, token_hash, csrf_token, expires_at, mfa, auth_time,
              platform_expires_at
            ) VALUES (
              :id, :user_id, :organization_id, :candidate_id, :token_hash, :csrf_token, :expires_at, :mfa, :auth_time,
              :platform_expires_at
            )
            """
        ),
        {
            "id": uuid7(),
            "user_id": user_id,
            "organization_id": organization_id,
            "candidate_id": candidate_id,
            "token_hash": hash_secret(raw),
            "csrf_token": csrf,
            "expires_at": expires_at,
            "mfa": mfa,
            "auth_time": auth_time,
            "platform_expires_at": platform_expires_at if mfa else None,
        },
    )
    return {"token": raw, "csrf": csrf}


def dev_login(session: Session, email: str, correlation_id: str) -> dict[str, str]:
    """Local-only shortcut, off unless SKILLFORGE_DEV_LOGIN=true. Never in production."""
    if get_settings().env != "local" or not get_settings().dev_login_enabled:
        raise NotFound("not found")
    user = _one(
        session,
        "SELECT id FROM users WHERE email = :email AND issuer = :issuer",
        {"email": email, "issuer": LOCAL_ISSUER},
    )
    if user is None:
        raise NotFound("not found")
    from skillforge.identity import start_staff_session

    # Dev login bypasses the identity provider entirely and exists only in local test runs, so it stands in for
    # an MFA sign-in. MFA enforcement itself is tested through the OIDC callback.
    return start_staff_session(session, user["id"], method="dev", correlation_id=correlation_id, mfa=True, auth_time=_now())


def require(principal: dict[str, Any], permission: str) -> None:
    require_any(principal, (permission,))


def require_any(principal: dict[str, Any], permissions: tuple[str, ...]) -> None:
    """Passes when the principal holds at least one of `permissions`. Organization permissions need an active organization."""
    platform_only = all(permission.startswith("platform.") for permission in permissions)
    held_platform = any(permission.startswith("platform.") and permission in principal["permissions"] for permission in permissions)
    if principal["organization_id"] is None and principal["candidate_id"] is None and not platform_only and not held_platform:
        raise OrganizationRequired("choose an organization first")
    if not set(permissions) & principal["permissions"]:
        raise PermissionDenied(f"missing permission {' or '.join(permissions)}")


def create_challenge(
    session: Session,
    principal: dict[str, Any],
    *,
    slug: str,
    type_key: str,
    title: str,
    instructions: str,
    difficulty: str,
    estimated_duration_seconds: int,
    options: list[dict[str, str]],
    correct_option_ids: list[str],
    scoring: str,
    penalize_extra: bool,
    rubric_max: Decimal,
    skills: list[str],
    tags: list[str],
    criteria: list[dict[str, Any]],
    author_notes: str,
    category_id: UUID | None,
    correlation_id: str,
) -> dict[str, Any]:
    from skillforge.challenges.markup import reject_html

    require(principal, "challenges.write")
    reject_html(instructions, field="/instructionsMarkdown")
    reject_html(author_notes, field="/authorNotes")
    for index, option in enumerate(options):
        reject_html(option.get("markdown") or "", field=f"/options/{index}/markdown")
    spec = challenge_type(type_key)
    if spec.needs_workspace and not get_settings().execution_enabled:
        raise ValidationFailed("this challenge type requires execution, which is disabled")
    if category_id is not None:
        from skillforge.challenges.categories import require_category

        require_category(session, category_id)
    challenge_id = uuid7()
    version_id = uuid7()
    organization_id = principal["organization_id"]
    configuration = spec.authoring_payload(
        options=options,
        correct_option_ids=correct_option_ids,
        scoring=scoring,
        penalize_extra=penalize_extra,
    )
    parsed = spec.parse_config(configuration)
    stored = parsed.model_dump(mode="json", by_alias=True)
    public_config = spec.public_projection(stored)
    drafts = spec.default_criteria(stored, rubric_max)
    if not drafts:
        raise ValidationFailed("at least one criterion is required")
    strategy = drafts[0].strategy_key
    rubric_rows = _rubric_rows(strategy, drafts, criteria, author_notes)
    maximum = sum((row["max_score"] for row in rubric_rows), Decimal("0"))
    session.execute(
        text(
            """
            INSERT INTO challenges (id, organization_id, slug, category_id)
            VALUES (:id, :organization_id, :slug, :category_id)
            """
        ),
        {"id": challenge_id, "organization_id": organization_id, "slug": slug, "category_id": category_id},
    )
    session.execute(
        text(
            """
            INSERT INTO challenge_versions (
              id, challenge_id, organization_id, version_number, state, type_key, type_version, title,
              difficulty, estimated_duration_seconds, max_score, instructions_markdown, configuration
            ) VALUES (
              :id, :challenge_id, :organization_id, 1, 'draft', :type_key, :type_version, :title,
              :difficulty, :duration, :max_score, :instructions, CAST(:configuration AS jsonb)
            )
            """
        ),
        {
            "id": version_id,
            "challenge_id": challenge_id,
            "organization_id": organization_id,
            "type_key": type_key,
            "type_version": spec.version,
            "title": title,
            "difficulty": difficulty,
            "duration": estimated_duration_seconds,
            "max_score": maximum,
            "instructions": instructions,
            "configuration": json.dumps(public_config),
        },
    )
    _attach_skills_and_tags(session, organization_id, version_id, skills, tags)
    for row in rubric_rows:
        session.execute(
            text(
                """
                INSERT INTO evaluation_criteria (
                  id, challenge_version_id, organization_id, key, name, weight, max_score,
                  strategy_key, required, configuration
                ) VALUES (
                  :id, :version_id, :organization_id, :key, :name, :weight, :max_score,
                  :strategy_key, true, CAST(:configuration AS jsonb)
                )
                """
            ),
            {
                "id": uuid7(),
                "version_id": version_id,
                "organization_id": organization_id,
                "key": row["key"],
                "name": row["name"],
                "weight": row["weight"],
                "max_score": row["max_score"],
                "strategy_key": strategy,
                "configuration": json.dumps(row["configuration"]),
            },
        )
    audit(
        session,
        organization_id=organization_id,
        actor_user_id=principal["user_id"],
        action="challenge.draft",
        resource_type="challenge_version",
        resource_id=str(version_id),
        correlation_id=correlation_id,
    )
    return {"challengeId": str(challenge_id), "versionId": str(version_id), "state": "draft"}


def _rubric_rows(
    strategy: str,
    drafts: list[Any],
    criteria: list[dict[str, Any]],
    author_notes: str,
) -> list[dict[str, Any]]:
    from skillforge.challenges.markup import reject_html

    if criteria and strategy != "manual_rubric":
        raise ValidationFailed("named rubric criteria are only valid for free text and scenario")
    if criteria:
        keys = [item["key"] for item in criteria]
        if len(keys) != len(set(keys)):
            raise ValidationFailed("criterion keys must be unique")
        rows = []
        for index, item in enumerate(criteria):
            reject_html(item.get("notes") or "", field=f"/criteria/{index}/notes")
            configuration = {"notes": item.get("notes") or "", "authorNotes": author_notes}
            rows.append(
                {
                    "key": item["key"],
                    "name": item["name"],
                    "weight": Decimal(str(item["weight"])),
                    "max_score": Decimal(str(item["max_score"])),
                    "configuration": configuration,
                }
            )
        return rows
    draft = drafts[0]
    configuration = dict(draft.configuration)
    if author_notes:
        configuration["authorNotes"] = author_notes
    return [
        {
            "key": "correctness",
            "name": "Correctness",
            "weight": draft.max_score,
            "max_score": draft.max_score,
            "configuration": configuration,
        }
    ]


def _skill_key(name: str) -> str:
    key = "".join(character.lower() if character.isalnum() else "-" for character in name.strip()).strip("-")
    if not key:
        raise ValidationFailed("skill is invalid")
    return key[:64]


def _attach_skills_and_tags(
    session: Session,
    organization_id: UUID,
    version_id: UUID,
    skills: list[str],
    tags: list[str],
) -> None:
    for name in dict.fromkeys(item.strip() for item in skills if item.strip()):
        skill_id = uuid7()
        session.execute(
            text(
                """
                INSERT INTO skills (id, organization_id, key, name)
                VALUES (:id, :organization_id, :key, :name)
                ON CONFLICT (organization_id, key) DO NOTHING
                """
            ),
            {"id": skill_id, "organization_id": organization_id, "key": _skill_key(name), "name": name[:200]},
        )
        stored = session.execute(
            text("SELECT id FROM skills WHERE organization_id = :organization_id AND key = :key"),
            {"organization_id": organization_id, "key": _skill_key(name)},
        ).scalar_one()
        session.execute(
            text(
                """
                INSERT INTO challenge_version_skills (challenge_version_id, skill_id, organization_id)
                VALUES (:version_id, :skill_id, :organization_id)
                ON CONFLICT DO NOTHING
                """
            ),
            {"version_id": version_id, "skill_id": stored, "organization_id": organization_id},
        )
    for name in dict.fromkeys(item.strip() for item in tags if item.strip()):
        tag_id = uuid7()
        session.execute(
            text(
                """
                INSERT INTO tags (id, organization_id, name)
                VALUES (:id, :organization_id, :name)
                ON CONFLICT (organization_id, name) DO NOTHING
                """
            ),
            {"id": tag_id, "organization_id": organization_id, "name": name[:80]},
        )
        stored = session.execute(
            text("SELECT id FROM tags WHERE organization_id = :organization_id AND name = :name"),
            {"organization_id": organization_id, "name": name[:80]},
        ).scalar_one()
        session.execute(
            text(
                """
                INSERT INTO challenge_version_tags (challenge_version_id, tag_id, organization_id)
                VALUES (:version_id, :tag_id, :organization_id)
                ON CONFLICT DO NOTHING
                """
            ),
            {"version_id": version_id, "tag_id": stored, "organization_id": organization_id},
        )


def publish_version(session: Session, principal: dict[str, Any], version_id: UUID, correlation_id: str) -> dict[str, Any]:
    require(principal, "challenges.publish")
    version = _one(
        session,
        "SELECT * FROM challenge_versions WHERE id = :id",
        {"id": version_id},
    )
    if version is None:
        raise NotFound("challenge version not found")
    if version["state"] not in {"draft", "in_review"}:
        raise Conflict("only a draft or in-review version can be published")
    spec = challenge_type(version["type_key"])
    if spec.needs_workspace and not get_settings().execution_enabled:
        raise ValidationFailed("execution is disabled")
    spec.parse_config(version["configuration"] or {})
    criteria = _all(
        session,
        "SELECT * FROM evaluation_criteria WHERE challenge_version_id = :id",
        {"id": version_id},
    )
    if not criteria:
        raise ValidationFailed("at least one criterion is required")
    allowed = spec.allowed_strategies
    for criterion in criteria:
        if criterion["strategy_key"] not in allowed:
            raise ValidationFailed("criterion strategy is not allowed for this type")
        scoring_strategy(criterion["strategy_key"]).parse_config(criterion["configuration"] or {})
        if Decimal(str(criterion["weight"])) <= 0:
            raise ValidationFailed("criterion weights must be positive")
    maximum = sum((Decimal(str(item["max_score"])) for item in criteria), Decimal("0"))
    digest = canonical_hash(version["instructions_markdown"] + json.dumps(version["configuration"], sort_keys=True, default=str))
    session.execute(
        text(
            """
            UPDATE challenge_versions
            SET state = 'published', published_at = now(), max_score = :max_score,
                content_digest = :digest, updated_at = now()
            WHERE id = :id AND state IN ('draft', 'in_review')
            """
        ),
        {"id": version_id, "max_score": maximum, "digest": digest},
    )
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action="challenge.publish",
        resource_type="challenge_version",
        resource_id=str(version_id),
        correlation_id=correlation_id,
    )
    return {"versionId": str(version_id), "state": "published"}


def create_event_with_item(
    session: Session,
    principal: dict[str, Any],
    *,
    version_id: UUID,
    title: str,
    duration_seconds: int,
    window_start: datetime,
    window_end: datetime,
    correlation_id: str,
    mode: str = "asynchronous",
) -> dict[str, Any]:
    require(principal, "assessments.schedule")
    version = _one(
        session,
        "SELECT id, state FROM challenge_versions WHERE id = :id",
        {"id": version_id},
    )
    if version is None or version["state"] != "published":
        raise NotFound("published challenge version not found")
    assessment_id = uuid7()
    item_id = uuid7()
    event_id = uuid7()
    organization_id = principal["organization_id"]
    session.execute(
        text(
            """
            INSERT INTO assessments (
              id, organization_id, title, status, duration_seconds, tools_policy, documentation_policy
            ) VALUES (
              :id, :organization_id, :title, 'draft', :duration_seconds,
              'No external collaboration.', 'Language documentation is allowed.'
            )
            """
        ),
        {
            "id": assessment_id,
            "organization_id": organization_id,
            "title": title,
            "duration_seconds": duration_seconds,
        },
    )
    session.execute(
        text(
            """
            INSERT INTO assessment_items (
              id, assessment_id, challenge_version_id, organization_id, position, weight, mandatory
            ) VALUES (
              :id, :assessment_id, :version_id, :organization_id, 1, 1, true
            )
            """
        ),
        {
            "id": item_id,
            "assessment_id": assessment_id,
            "version_id": version_id,
            "organization_id": organization_id,
        },
    )
    session.execute(
        text("UPDATE assessments SET status = 'published', updated_at = now() WHERE id = :id"),
        {"id": assessment_id},
    )
    session.execute(
        text(
            """
            INSERT INTO assessment_events (
              id, organization_id, assessment_id, mode, window_start, window_end, status
            ) VALUES (
              :id, :organization_id, :assessment_id, :mode, :window_start, :window_end, 'open'
            )
            """
        ),
        {
            "id": event_id,
            "organization_id": organization_id,
            "assessment_id": assessment_id,
            "mode": mode,
            "window_start": window_start,
            "window_end": window_end,
        },
    )
    audit(
        session,
        organization_id=organization_id,
        actor_user_id=principal["user_id"],
        action="assessment.schedule",
        resource_type="assessment_event",
        resource_id=str(event_id),
        correlation_id=correlation_id,
    )
    return {"assessmentId": str(assessment_id), "eventId": str(event_id), "mode": mode}


def _ensure_candidate_membership(session: Session, organization_id: UUID, user_id: UUID) -> None:
    existing = _one(
        session,
        """
        SELECT id FROM organization_memberships
        WHERE organization_id = :organization_id AND user_id = :user_id
        """,
        {"organization_id": organization_id, "user_id": user_id},
    )
    role = _one(session, "SELECT id FROM roles WHERE key = 'candidate'", {})
    if role is None:
        raise Conflict("the candidate role is not seeded")
    if existing is None:
        membership_id = uuid7()
        session.execute(
            text(
                """
                INSERT INTO organization_memberships (id, organization_id, user_id, status)
                VALUES (:id, :organization_id, :user_id, 'active')
                """
            ),
            {"id": membership_id, "organization_id": organization_id, "user_id": user_id},
        )
    else:
        membership_id = existing["id"]
        session.execute(
            text(
                """
                UPDATE organization_memberships
                SET status = 'active', updated_at = now()
                WHERE id = :id
                """
            ),
            {"id": membership_id},
        )
    session.execute(
        text(
            """
            INSERT INTO membership_roles (membership_id, role_id, organization_id)
            VALUES (:membership_id, :role_id, :organization_id)
            ON CONFLICT DO NOTHING
            """
        ),
        {
            "membership_id": membership_id,
            "role_id": role["id"],
            "organization_id": organization_id,
        },
    )


def invite_candidate(
    session: Session,
    principal: dict[str, Any],
    *,
    event_id: UUID,
    email: str,
    display_name: str,
    accommodation_seconds: int,
    correlation_id: str,
) -> dict[str, Any]:
    require(principal, "assessments.invite")
    event = _one(session, "SELECT * FROM assessment_events WHERE id = :id", {"id": event_id})
    if event is None:
        raise NotFound("event not found")
    if event["status"] != "open":
        raise Conflict("the event is not open")
    organization_id = principal["organization_id"]
    email = email.strip().lower()
    candidate = _one(
        session,
        """
        SELECT id, user_id, status FROM candidates
        WHERE organization_id = :organization_id AND email = :email AND status <> 'deleted'
        """,
        {"organization_id": organization_id, "email": email},
    )
    if candidate is not None and candidate["status"] in {"withdrawn", "archived", "deletion_pending"}:
        raise Conflict("candidate cannot be invited in the current status")
    if candidate is None:
        candidate_id = uuid7()
        user_id = uuid7()
        session.execute(
            text(
                """
                INSERT INTO users (id, issuer, subject, email, display_name)
                VALUES (:id, :issuer, :subject, :email, :display_name)
                """
            ),
            {
                "id": user_id,
                "issuer": INVITATION_ISSUER,
                "subject": str(candidate_id),
                "email": email,
                "display_name": display_name,
            },
        )
        session.execute(
            text(
                """
                INSERT INTO candidates (id, organization_id, user_id, email, display_name, status)
                VALUES (:id, :organization_id, :user_id, :email, :display_name, 'invited')
                """
            ),
            {
                "id": candidate_id,
                "organization_id": organization_id,
                "user_id": user_id,
                "email": email,
                "display_name": display_name,
            },
        )
        candidate = {"id": candidate_id, "user_id": user_id}
    elif candidate["user_id"] is None:
        user_id = uuid7()
        session.execute(
            text(
                """
                INSERT INTO users (id, issuer, subject, email, display_name)
                VALUES (:id, :issuer, :subject, :email, :display_name)
                """
            ),
            {
                "id": user_id,
                "issuer": INVITATION_ISSUER,
                "subject": str(candidate["id"]),
                "email": email,
                "display_name": display_name,
            },
        )
        session.execute(
            text("UPDATE candidates SET user_id = :user_id, updated_at = now() WHERE id = :id"),
            {"user_id": user_id, "id": candidate["id"]},
        )
        candidate = {"id": candidate["id"], "user_id": user_id}
    _ensure_candidate_membership(session, organization_id, candidate["user_id"])
    existing = _one(
        session,
        """
        SELECT id FROM assignments
        WHERE event_id = :event_id AND candidate_id = :candidate_id
        """,
        {"event_id": event_id, "candidate_id": candidate["id"]},
    )
    if existing is not None:
        raise Conflict("the candidate already has an assignment on this event")
    assignment_id = uuid7()
    try:
        session.execute(
            text(
                """
                INSERT INTO assignments (
                  id, organization_id, event_id, candidate_id, accommodation_seconds, status
                ) VALUES (
                  :id, :organization_id, :event_id, :candidate_id, :accommodation_seconds, 'invited'
                )
                """
            ),
            {
                "id": assignment_id,
                "organization_id": organization_id,
                "event_id": event_id,
                "candidate_id": candidate["id"],
                "accommodation_seconds": accommodation_seconds,
            },
        )
    except IntegrityError as exc:
        raise Conflict("the candidate already has an assignment on this event") from exc
    raw_token = secrets.token_urlsafe(32)
    session.execute(
        text(
            """
            INSERT INTO invitations (id, organization_id, assignment_id, token_hash, expires_at)
            VALUES (:id, :organization_id, :assignment_id, :token_hash, :expires_at)
            """
        ),
        {
            "id": uuid7(),
            "organization_id": organization_id,
            "assignment_id": assignment_id,
            "token_hash": hash_secret(raw_token),
            "expires_at": _now() + timedelta(hours=get_settings().invitation_ttl_hours),
        },
    )
    organization = _one(
        session,
        "SELECT name, retention_days, retention_auto_delete, settings FROM organizations WHERE id = :id",
        {"id": organization_id},
    )
    assessment = _one(session, "SELECT title FROM assessments WHERE id = :id", {"id": event["assessment_id"]})
    privacy_notice_url, _lawful_basis_note = privacy_fields(organization["settings"] if organization else {})
    notification_id = uuid7()
    mail_payload = {
        "organizationName": organization["name"] if organization else "",
        "assessmentTitle": assessment["title"] if assessment else "",
        # A period is stated only when the organization deletes automatically after it (issue #232).
        "retentionDays": (
            int(organization["retention_days"])
            if organization and organization["retention_auto_delete"] and organization["retention_days"] is not None
            else None
        ),
        "privacyNoticeUrl": privacy_notice_url,
    }
    session.execute(
        text(
            """
            INSERT INTO notifications (
              id, organization_id, candidate_id, recipient, channel, template_key, payload, state
            ) VALUES (
              :id, :organization_id, :candidate_id, :recipient, 'email', 'invitation', CAST(:payload AS jsonb), 'pending'
            )
            """
        ),
        {
            "id": notification_id,
            "organization_id": organization_id,
            "candidate_id": candidate["id"],
            "recipient": email,
            "payload": json.dumps(mail_payload),
        },
    )
    session.execute(
        text(
            """
            INSERT INTO outbox_messages (id, organization_id, event_type, payload)
            VALUES (:id, :organization_id, 'notification.invitation', CAST(:payload AS jsonb))
            """
        ),
        {
            "id": uuid7(),
            "organization_id": organization_id,
            "payload": json.dumps(
                {
                    "notificationId": str(notification_id),
                    "assignmentId": str(assignment_id),
                    "candidateId": str(candidate["id"]),
                    "recipient": email,
                    "organizationName": mail_payload["organizationName"],
                    "assessmentTitle": mail_payload["assessmentTitle"],
                    "retentionDays": mail_payload["retentionDays"],
                    "privacyNoticeUrl": mail_payload["privacyNoticeUrl"],
                    "tokenCipher": encrypt_token(raw_token),
                }
            ),
        },
    )
    audit(
        session,
        organization_id=organization_id,
        actor_user_id=principal["user_id"],
        action="invitation.issued",
        resource_type="assignment",
        resource_id=str(assignment_id),
        correlation_id=correlation_id,
    )
    result: dict[str, Any] = {"assignmentId": str(assignment_id), "candidateId": str(candidate["id"])}
    if get_settings().env == "local":
        result["token"] = raw_token
    return result


_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def invite_candidates_batch(
    session: Session,
    principal: dict[str, Any],
    *,
    event_id: UUID,
    rows: list[dict[str, Any]],
    correlation_id: str,
) -> dict[str, Any]:
    require(principal, "assessments.invite")
    event = _one(session, "SELECT * FROM assessment_events WHERE id = :id", {"id": event_id})
    if event is None:
        raise NotFound("event not found")
    if event["status"] != "open":
        raise Conflict("the event is not open")
    results: list[dict[str, Any]] = []
    for row in rows:
        email = str(row.get("email") or "").strip().lower()
        display_name = str(row.get("display_name") or email)
        accommodation_seconds = int(row.get("accommodation_seconds") or 0)
        nested = session.begin_nested()
        try:
            if not _EMAIL.match(email):
                raise ValidationFailed("email is invalid")
            invited = invite_candidate(
                session,
                principal,
                event_id=event_id,
                email=email,
                display_name=display_name,
                accommodation_seconds=accommodation_seconds,
                correlation_id=correlation_id,
            )
            nested.commit()
            session.commit()
            apply_context(
                session,
                organization_id=str(principal["organization_id"]) if principal.get("organization_id") else None,
                user_id=str(principal["user_id"]) if principal.get("user_id") else None,
                candidate_id=str(principal["candidate_id"]) if principal.get("candidate_id") else None,
                platform_admin=bool(principal.get("platform_admin")),
            )
            item = {"email": email, "status": "invited", **invited}
            results.append(item)
        except (SkillForgeError, IntegrityError) as exc:
            nested.rollback()
            detail = exc.detail if isinstance(exc, SkillForgeError) else "invitation could not be created"
            results.append({"email": email, "status": "failed", "detail": detail})
    return {"results": results}


def redeem_invitation(session: Session, token: str, correlation_id: str) -> dict[str, str]:
    found = _one(
        session,
        "SELECT * FROM skillforge_lookup_invitation(:token_hash)",
        {"token_hash": hash_secret(token)},
    )
    if found is None or found["used_at"] is not None or found["revoked_at"] is not None:
        raise NotFound("invitation not found")
    if found["expires_at"] < _now():
        raise NotFound("invitation not found")
    apply_context(
        session,
        organization_id=str(found["organization_id"]),
        user_id=None,
        candidate_id=None,
        platform_admin=False,
    )
    organization = _one(session, "SELECT status FROM organizations WHERE id = :id", {"id": found["organization_id"]})
    if organization is None or organization["status"] != "active":
        raise NotFound("invitation not found")
    assignment = _one(session, "SELECT * FROM assignments WHERE id = :id", {"id": found["assignment_id"]})
    if assignment is None:
        raise NotFound("invitation not found")
    candidate = _one(session, "SELECT * FROM candidates WHERE id = :id", {"id": assignment["candidate_id"]})
    if candidate is None or candidate["user_id"] is None or candidate["status"] in {"deletion_pending", "deleted"}:
        raise NotFound("invitation not found")
    locked = _one(
        session,
        "SELECT used_at, revoked_at, expires_at FROM invitations WHERE id = :id FOR UPDATE",
        {"id": found["id"]},
    )
    if locked is None or locked["used_at"] is not None or locked["revoked_at"] is not None or locked["expires_at"] < _now():
        raise NotFound("invitation not found")
    session.execute(
        text("UPDATE invitations SET used_at = now() WHERE id = :id AND used_at IS NULL"),
        {"id": found["id"]},
    )
    session.execute(
        text("UPDATE assignments SET status = 'accepted', updated_at = now() WHERE id = :id"),
        {"id": assignment["id"]},
    )
    session.execute(
        text("UPDATE candidates SET status = 'active', updated_at = now() WHERE id = :id AND status = 'invited'"),
        {"id": candidate["id"]},
    )
    issued = issue_session(
        session,
        user_id=candidate["user_id"],
        organization_id=found["organization_id"],
        candidate_id=candidate["id"],
    )
    audit(
        session,
        organization_id=found["organization_id"],
        actor_user_id=candidate["user_id"],
        action="invitation.redeemed",
        resource_type="assignment",
        resource_id=str(assignment["id"]),
        correlation_id=correlation_id,
    )
    issued["assignmentId"] = str(assignment["id"])
    return issued


def start_attempt(
    session: Session,
    principal: dict[str, Any],
    assignment_id: UUID,
    *,
    now: datetime | None = None,
    correlation_id: str,
) -> dict[str, Any]:
    require(principal, "attempts.take")
    now = now or _now()
    assignment = _one(session, "SELECT * FROM assignments WHERE id = :id", {"id": assignment_id})
    if assignment is None:
        raise NotFound("assignment not found")
    if principal["candidate_id"] and assignment["candidate_id"] != principal["candidate_id"]:
        raise NotFound("assignment not found")
    organization_status = session.execute(
        text("SELECT skillforge_organization_status(:id)"),
        {"id": principal["organization_id"]},
    ).scalar()
    if organization_status != "active":
        raise Conflict("the organization is not active")
    apply_context(
        session,
        organization_id=str(principal["organization_id"]),
        user_id=str(principal["user_id"]),
        candidate_id=None,
        platform_admin=False,
    )
    event = _one(session, "SELECT * FROM assessment_events WHERE id = :id", {"id": assignment["event_id"]})

    if event is None or event["status"] != "open" or not (event["window_start"] <= now <= event["window_end"]):
        raise Conflict("the assessment window is not open")
    existing = _one(session, "SELECT id, state FROM attempts WHERE assignment_id = :id", {"id": assignment_id})
    if existing is not None:
        return {"attemptId": str(existing["id"]), "state": existing["state"], "replayed": True}
    candidate = _one(session, "SELECT status FROM candidates WHERE id = :id", {"id": assignment["candidate_id"]})
    if candidate is None or candidate["status"] in {"withdrawn", "archived", "deletion_pending", "deleted"}:
        raise Conflict("candidate cannot start a new attempt")
    assessment = _one(session, "SELECT * FROM assessments WHERE id = :id", {"id": event["assessment_id"]})
    items = _all(
        session,
        """
        SELECT ai.*, cv.title, cv.type_key, cv.instructions_markdown, cv.configuration, cv.content_digest
        FROM assessment_items ai
        JOIN challenge_versions cv ON cv.id = ai.challenge_version_id
        WHERE ai.assessment_id = :assessment_id
        ORDER BY ai.position
        """,
        {"assessment_id": event["assessment_id"]},
    )
    if assessment is not None and assessment["randomize_order"]:
        secrets.SystemRandom().shuffle(items)
        for index, item in enumerate(items, start=1):
            item["position"] = index
    snapshot_items = []
    for item in items:
        criteria = _all(
            session,
            """
            SELECT id, key, weight, max_score, strategy_key, required
            FROM evaluation_criteria WHERE challenge_version_id = :id
            """,
            {"id": item["challenge_version_id"]},
        )
        snapshot_items.append(
            {
                "challengeVersionId": str(item["challenge_version_id"]),
                "position": item["position"],
                "weight": float(item["weight"]),
                "mandatory": item["mandatory"],
                "title": item["title"],
                "type": item["type_key"],
                "instructionsMarkdown": item["instructions_markdown"],
                "publicConfig": public_projection(item["type_key"], item["configuration"] or {}),
                "contentDigest": item["content_digest"],
                "criteria": [
                    {
                        "id": str(criterion["id"]),
                        "key": criterion["key"],
                        "weight": float(criterion["weight"]),
                        "maxScore": float(criterion["max_score"]),
                        "strategyKey": criterion["strategy_key"],
                        "required": criterion["required"],
                    }
                    for criterion in criteria
                ],
            }
        )
    assert assessment is not None
    deadline = now + timedelta(seconds=int(assessment["duration_seconds"]) + int(assignment["accommodation_seconds"]))
    snapshot = {
        "schemaVersion": 1,
        "durationSeconds": assessment["duration_seconds"],
        "toolsPolicy": assessment["tools_policy"],
        "documentationPolicy": assessment["documentation_policy"],
        "items": snapshot_items,
    }
    snapshot_text = json.dumps(snapshot, sort_keys=True)
    attempt_id = uuid7()
    session.execute(
        text(
            """
            INSERT INTO attempts (
              id, organization_id, assignment_id, candidate_id, state, snapshot, snapshot_digest,
              server_started_at, server_deadline_at, observation_enabled
            ) VALUES (
              :id, :organization_id, :assignment_id, :candidate_id, 'in_progress',
              CAST(:snapshot AS jsonb), :digest, :started, :deadline, false
            )
            ON CONFLICT (assignment_id) DO NOTHING
            RETURNING id
            """
        ),
        {
            "id": attempt_id,
            "organization_id": principal["organization_id"],
            "assignment_id": assignment_id,
            "candidate_id": assignment["candidate_id"],
            "snapshot": snapshot_text,
            "digest": canonical_hash(snapshot_text),
            "started": now,
            "deadline": deadline,
        },
    )
    inserted = session.execute(
        text("SELECT id FROM attempts WHERE id = :id"),
        {"id": attempt_id},
    ).scalar_one_or_none()
    if inserted is None:
        winner = _one(
            session,
            "SELECT id, state FROM attempts WHERE assignment_id = :id",
            {"id": assignment_id},
        )
        if winner is None:
            raise Conflict("the attempt could not be started")
        return {"attemptId": str(winner["id"]), "state": winner["state"], "replayed": True}
    for item in items:
        session.execute(
            text(
                """
                INSERT INTO attempt_items (
                  id, attempt_id, organization_id, candidate_id, challenge_version_id,
                  position, weight, mandatory, state
                ) VALUES (
                  :id, :attempt_id, :organization_id, :candidate_id, :challenge_version_id,
                  :position, :weight, :mandatory, 'in_progress'
                )
                """
            ),
            {
                "id": uuid7(),
                "attempt_id": attempt_id,
                "organization_id": principal["organization_id"],
                "candidate_id": assignment["candidate_id"],
                "challenge_version_id": item["challenge_version_id"],
                "position": item["position"],
                "weight": item["weight"],
                "mandatory": item["mandatory"],
            },
        )
    session.execute(
        text("UPDATE assignments SET status = 'in_progress', updated_at = now() WHERE id = :id"),
        {"id": assignment_id},
    )
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action="attempt.started",
        resource_type="attempt",
        resource_id=str(attempt_id),
        correlation_id=correlation_id,
    )
    return {"attemptId": str(attempt_id), "state": "in_progress", "serverDeadlineAt": deadline.isoformat()}


def update_assignment_accommodation(
    session: Session,
    principal: dict[str, Any],
    assignment_id: UUID,
    accommodation_seconds: int,
    *,
    correlation_id: str,
) -> dict[str, Any]:
    require(principal, "assessments.invite")
    assignment = _one(session, "SELECT * FROM assignments WHERE id = :id", {"id": assignment_id})
    if assignment is None:
        raise NotFound("assignment not found")
    attempt = _one(
        session,
        "SELECT id, state, snapshot, server_started_at, server_deadline_at FROM attempts WHERE assignment_id = :id",
        {"id": assignment_id},
    )
    deadline = None if attempt is None else attempt["server_deadline_at"]
    if attempt is not None:
        if attempt["state"] != "in_progress":
            raise Conflict("accommodation can extend only an open attempt")
        duration_seconds = int(attempt["snapshot"]["durationSeconds"])
        proposed = attempt["server_started_at"] + timedelta(seconds=duration_seconds + accommodation_seconds)
        if proposed > attempt["server_deadline_at"]:
            session.execute(
                text("UPDATE attempts SET server_deadline_at = :deadline, updated_at = now() WHERE id = :id"),
                {"deadline": proposed, "id": attempt["id"]},
            )
            deadline = proposed
        elif accommodation_seconds < int(assignment["accommodation_seconds"]):
            raise Conflict("accommodation cannot shorten an open attempt")
    session.execute(
        text("UPDATE assignments SET accommodation_seconds = :seconds, updated_at = now() WHERE id = :id"),
        {"seconds": accommodation_seconds, "id": assignment_id},
    )
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action="assignment.accommodation",
        resource_type="assignment",
        resource_id=str(assignment_id),
        correlation_id=correlation_id,
        metadata={"accommodationSeconds": accommodation_seconds},
    )
    payload: dict[str, Any] = {
        "assignmentId": str(assignment_id),
        "accommodationSeconds": accommodation_seconds,
    }
    if deadline is not None:
        payload["serverDeadlineAt"] = deadline.isoformat()
    return payload


def _attempt_for_principal(session: Session, principal: dict[str, Any], attempt_id: UUID) -> dict[str, Any]:
    attempt = _one(session, "SELECT * FROM attempts WHERE id = :id", {"id": attempt_id})
    if attempt is None:
        raise NotFound("attempt not found")
    if principal["candidate_id"] and attempt["candidate_id"] != principal["candidate_id"]:
        raise NotFound("attempt not found")
    return attempt


def _expire_open_attempt(session: Session, attempt_id: UUID, assignment_id: UUID) -> None:
    session.execute(text("UPDATE attempts SET state = 'expired', updated_at = now() WHERE id = :id"), {"id": attempt_id})
    session.execute(
        text("UPDATE assignments SET status = 'expired', updated_at = now() WHERE id = :id"),
        {"id": assignment_id},
    )
    # get_session rolls back on the DeadlinePassed exception, so the expiry must commit first.
    session.commit()


def expire_due_attempts() -> int:
    """Move due in-progress attempts to expired. A second run is a no-op."""
    session = session_factory()()
    expired = 0
    try:
        rows = session.execute(text("SELECT * FROM skillforge_due_attempts()")).mappings().all()
        for row in rows:
            apply_context(
                session,
                organization_id=str(row["organization_id"]),
                user_id=None,
                candidate_id=None,
                platform_admin=False,
            )
            updated = (
                session.execute(
                    text(
                        """
                        UPDATE attempts
                        SET state = 'expired', updated_at = now()
                        WHERE id = :id AND state = 'in_progress' AND server_deadline_at < now()
                        RETURNING assignment_id
                        """
                    ),
                    {"id": row["id"]},
                )
                .mappings()
                .first()
            )
            if updated is None:
                session.rollback()
                continue
            session.execute(
                text(
                    """
                    UPDATE assignments
                    SET status = 'expired', updated_at = now()
                    WHERE id = :id AND status = 'in_progress'
                    """
                ),
                {"id": updated["assignment_id"]},
            )
            session.commit()
            expired += 1
        return expired
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def save_draft(
    session: Session,
    principal: dict[str, Any],
    attempt_id: UUID,
    item_id: UUID,
    draft: dict[str, Any],
    draft_version: int,
) -> dict[str, Any]:
    require(principal, "attempts.take")
    attempt = _attempt_for_principal(session, principal, attempt_id)
    if attempt["state"] != "in_progress":
        raise Conflict("attempt is not in progress")
    if _now() > attempt["server_deadline_at"]:
        _expire_open_attempt(session, attempt_id, attempt["assignment_id"])
        raise DeadlinePassed("the server deadline has passed")
    item = _one(session, "SELECT * FROM attempt_items WHERE id = :id AND attempt_id = :attempt_id", {"id": item_id, "attempt_id": attempt_id})
    if item is None:
        raise NotFound("item not found")
    if item["draft_version"] != draft_version:
        raise Conflict("the draft was updated in another tab")
    stored = trusted_submission(draft)
    updated = session.execute(
        text(
            """
            UPDATE attempt_items
            SET draft = CAST(:draft AS jsonb), draft_version = draft_version + 1, state = 'in_progress'
            WHERE id = :id AND draft_version = :draft_version
            RETURNING draft_version
            """
        ),
        {"id": item_id, "draft": json.dumps(stored), "draft_version": draft_version},
    ).first()
    if updated is None:
        raise Conflict("the draft was updated in another tab")
    return {"draftVersion": draft_version + 1}


def _public_item_assets(session: Session, version_id: Any) -> list[dict[str, Any]]:
    rows = _all(
        session,
        """
        SELECT id, kind, visibility, media_type, byte_size
        FROM challenge_assets
        WHERE challenge_version_id = :id AND visibility = 'public'
        ORDER BY created_at, id
        """,
        {"id": version_id},
    )
    return [
        {
            "id": str(row["id"]),
            "kind": row["kind"],
            "visibility": row["visibility"],
            "mediaType": row["media_type"],
            "byteSize": row["byte_size"],
        }
        for row in rows
    ]


def candidate_view(session: Session, principal: dict[str, Any], attempt_id: UUID) -> dict[str, Any]:
    attempt = _attempt_for_principal(session, principal, attempt_id)
    items = _all(
        session,
        "SELECT * FROM attempt_items WHERE attempt_id = :id ORDER BY position",
        {"id": attempt_id},
    )
    snapshot_by_version = {item["challengeVersionId"]: item for item in attempt["snapshot"]["items"]}
    projected = []
    for item in items:
        public = snapshot_by_version[str(item["challenge_version_id"])]
        body = dict(public)
        body.pop("criteria", None)
        projected.append(
            {
                "id": str(item["id"]),
                "position": item["position"],
                "state": item["state"],
                "draft": item["draft"],
                "draftVersion": item["draft_version"],
                "title": body["title"],
                "type": body["type"],
                "instructionsMarkdown": body["instructionsMarkdown"],
                "publicConfig": body["publicConfig"],
                "assets": _public_item_assets(session, item["challenge_version_id"]),
            }
        )
    payload = {
        "id": str(attempt["id"]),
        "state": attempt["state"],
        "serverNow": _now().isoformat(),
        "serverDeadlineAt": attempt["server_deadline_at"].isoformat(),
        "policy": {
            "tools": attempt["snapshot"]["toolsPolicy"],
            "documentation": attempt["snapshot"]["documentationPolicy"],
        },
        "items": projected,
        "observationEnabled": attempt["observation_enabled"],
    }
    encoded = json.dumps(payload)
    if "correctOptionIds" in encoded:
        raise RuntimeError("candidate projection leaked an answer key")
    return payload


def list_item_evaluations(
    session: Session,
    principal: dict[str, Any],
    attempt_id: UUID,
    item_id: UUID,
) -> dict[str, Any]:
    require_any(principal, ("assessments.score", "assessments.monitor"))
    if principal.get("candidate_id"):
        raise NotFound("attempt not found")
    attempt = _attempt_for_principal(session, principal, attempt_id)
    item = _one(
        session,
        "SELECT * FROM attempt_items WHERE id = :id AND attempt_id = :attempt_id",
        {"id": item_id, "attempt_id": attempt_id},
    )
    if item is None:
        raise NotFound("item not found")
    rows = _all(
        session,
        """
        SELECT e.id, e.criterion_id, c.key AS criterion_key, e.score, e.max_score,
               e.strategy_key, e.strategy_version, e.state, e.official, e.advisory,
               e.attempt_number, e.evidence
        FROM evaluations e
        JOIN evaluation_criteria c ON c.id = e.criterion_id
        WHERE e.attempt_item_id = :item_id
        ORDER BY c.key, e.attempt_number
        """,
        {"item_id": item_id},
    )
    evaluations = []
    for row in rows:
        evidence = row["evidence"] or {}
        encoded = json.dumps(evidence)
        if "correctOptionIds" in encoded:
            raise RuntimeError("evaluation evidence leaked an answer key")
        evaluations.append(
            {
                "id": str(row["id"]),
                "criterionId": str(row["criterion_id"]),
                "criterionKey": row["criterion_key"],
                "score": None if row["score"] is None else float(row["score"]),
                "maxScore": None if row["max_score"] is None else float(row["max_score"]),
                "strategyKey": row["strategy_key"],
                "strategyVersion": row["strategy_version"],
                "state": row["state"],
                "official": row["official"],
                "advisory": row["advisory"],
                "attemptNumber": row["attempt_number"],
                "evidence": evidence,
            }
        )
    criteria = _all(
        session,
        """
        SELECT id, key, name, max_score, strategy_key, required
        FROM evaluation_criteria
        WHERE challenge_version_id = :id
        ORDER BY key
        """,
        {"id": item["challenge_version_id"]},
    )
    reviews = _all(
        session,
        """
        SELECT id, criterion_id, reviewer_user_id, score, comments, created_at
        FROM manual_reviews
        WHERE attempt_item_id = :item_id
        ORDER BY created_at, id
        """,
        {"item_id": item_id},
    )
    latest_by_criterion: dict[str, str] = {}
    for review in reviews:
        latest_by_criterion[str(review["criterion_id"])] = str(review["id"])
    payload = {
        "attemptId": str(attempt["id"]),
        "itemId": str(item["id"]),
        "evaluations": evaluations,
        "criteria": [
            {
                "id": str(criterion["id"]),
                "key": criterion["key"],
                "name": criterion["name"],
                "maxScore": float(criterion["max_score"]),
                "strategyKey": criterion["strategy_key"],
                "required": criterion["required"],
            }
            for criterion in criteria
        ],
        "manualReviews": [
            {
                "id": str(review["id"]),
                "criterionId": str(review["criterion_id"]),
                "reviewerUserId": str(review["reviewer_user_id"]),
                "score": float(review["score"]),
                "comments": review["comments"],
                "createdAt": review["created_at"].isoformat(),
                "official": latest_by_criterion[str(review["criterion_id"])] == str(review["id"]),
            }
            for review in reviews
        ],
    }
    encoded = json.dumps(payload)
    if "correctOptionIds" in encoded:
        raise RuntimeError("evaluation projection leaked an answer key")
    return payload


def submit_attempt(
    session: Session,
    principal: dict[str, Any],
    attempt_id: UUID,
    *,
    now: datetime | None = None,
    correlation_id: str,
) -> dict[str, Any]:
    require(principal, "attempts.take")
    now = now or _now()
    attempt = _attempt_for_principal(session, principal, attempt_id)
    if attempt["state"] in {"submitted", "evaluating", "evaluated"}:
        return {"attemptId": str(attempt_id), "state": attempt["state"], "replayed": True}
    if now > attempt["server_deadline_at"]:
        _expire_open_attempt(session, attempt_id, attempt["assignment_id"])
        raise DeadlinePassed("the server deadline has passed")
    items = _all(session, "SELECT * FROM attempt_items WHERE attempt_id = :id", {"id": attempt_id})
    for item in items:
        payload = json.dumps(item["draft"], sort_keys=True, default=str)
        session.execute(
            text(
                """
                INSERT INTO submissions (
                  id, attempt_item_id, organization_id, candidate_id, submitted_at, payload, content_digest, is_final
                ) VALUES (
                  :id, :item_id, :organization_id, :candidate_id, :submitted_at, CAST(:payload AS jsonb), :digest, true
                )
                """
            ),
            {
                "id": uuid7(),
                "item_id": item["id"],
                "organization_id": attempt["organization_id"],
                "candidate_id": attempt["candidate_id"],
                "submitted_at": now,
                "payload": payload,
                "digest": canonical_hash(payload),
            },
        )
        session.execute(
            text("UPDATE attempt_items SET state = 'submitted' WHERE id = :id"),
            {"id": item["id"]},
        )
    session.execute(
        text(
            """
            UPDATE attempts
            SET state = 'submitted', submitted_at = :submitted_at, updated_at = now()
            WHERE id = :id
            """
        ),
        {"id": attempt_id, "submitted_at": now},
    )
    session.execute(
        text("UPDATE assignments SET status = 'submitted', updated_at = now() WHERE id = :id"),
        {"id": attempt["assignment_id"]},
    )
    # outbox_messages is staff-visible. Candidate scope cannot insert the evaluation row.
    apply_context(
        session,
        organization_id=str(attempt["organization_id"]),
        user_id=None,
        candidate_id=None,
        platform_admin=False,
    )
    outbox_id = uuid7()
    session.execute(
        text(
            """
            INSERT INTO outbox_messages (id, organization_id, event_type, payload)
            VALUES (
              :id, :organization_id, 'evaluation.requested', CAST(:payload AS jsonb)
            )
            """
        ),
        {
            "id": outbox_id,
            "organization_id": attempt["organization_id"],
            "payload": json.dumps({"attemptId": str(attempt_id)}),
        },
    )
    audit(
        session,
        organization_id=attempt["organization_id"],
        actor_user_id=principal["user_id"],
        action="attempt.submitted",
        resource_type="attempt",
        resource_id=str(attempt_id),
        correlation_id=correlation_id,
    )
    refreshed = _one(session, "SELECT state FROM attempts WHERE id = :id", {"id": attempt_id})
    assert refreshed is not None
    return {"attemptId": str(attempt_id), "state": refreshed["state"]}


def evaluate_attempt(session: Session, organization_id: UUID, attempt_id: UUID) -> None:
    from skillforge.evaluation.service import evaluate_attempt as run_evaluations

    apply_context(session, organization_id=str(organization_id), user_id=None, candidate_id=None, platform_admin=False)
    run_evaluations(session, organization_id, attempt_id)
    recompute_scores(session, attempt_id)
    session.execute(
        text("UPDATE attempts SET state = 'evaluated', updated_at = now() WHERE id = :id AND state IN ('submitted', 'evaluating', 'evaluated')"),
        {"id": attempt_id},
    )
    ensure_draft_report(session, attempt_id)


def recompute_scores(session: Session, attempt_id: UUID) -> None:
    items = _all(session, "SELECT * FROM attempt_items WHERE attempt_id = :id", {"id": attempt_id})
    total = Decimal("0")
    maximum = Decimal("0")
    complete = True
    for item in items:
        criteria = _all(
            session,
            "SELECT * FROM evaluation_criteria WHERE challenge_version_id = :id",
            {"id": item["challenge_version_id"]},
        )
        official_criteria = [criterion for criterion in criteria if criterion["strategy_key"] != "ai_advisory"]
        weight_sum = sum((Decimal(str(criterion["weight"])) for criterion in official_criteria), Decimal("0"))
        earned = Decimal("0")
        max_points = Decimal("0")
        for criterion in official_criteria:
            criterion_weight = Decimal(str(criterion["weight"]))
            max_points += Decimal(str(criterion["max_score"])) * criterion_weight
            if criterion["strategy_key"] == "manual_rubric":
                review = _one(
                    session,
                    """
                    SELECT score FROM manual_reviews
                    WHERE attempt_item_id = :item_id AND criterion_id = :criterion_id
                    ORDER BY created_at DESC LIMIT 1
                    """,
                    {"item_id": item["id"], "criterion_id": criterion["id"]},
                )
                if review is None:
                    if criterion["required"]:
                        complete = False
                    continue
                earned += Decimal(str(review["score"])) * criterion_weight
                continue
            official = _one(
                session,
                """
                SELECT score FROM evaluations
                WHERE attempt_item_id = :item_id AND criterion_id = :criterion_id
                  AND official = true AND state = 'succeeded'
                ORDER BY created_at DESC LIMIT 1
                """,
                {"item_id": item["id"], "criterion_id": criterion["id"]},
            )
            if official is None:
                if criterion["required"]:
                    complete = False
                continue
            earned += Decimal(str(official["score"])) * criterion_weight
        if weight_sum == 0:
            continue
        item_score = (earned * Decimal(str(item["weight"])) / weight_sum).quantize(Decimal("0.01"))
        item_max = (max_points * Decimal(str(item["weight"])) / weight_sum).quantize(Decimal("0.01"))
        session.execute(
            text("UPDATE attempt_items SET score = :score WHERE id = :id"),
            {"id": item["id"], "score": item_score},
        )
        total += item_score
        maximum += item_max
    session.execute(
        text(
            """
            UPDATE attempts
            SET score_total = :total, score_max = :maximum, updated_at = now()
            WHERE id = :id
            """
        ),
        {
            "id": attempt_id,
            "total": total if complete else None,
            "maximum": maximum if complete else None,
        },
    )


def add_manual_review(
    session: Session,
    principal: dict[str, Any],
    *,
    attempt_id: UUID,
    item_id: UUID,
    score: Decimal,
    comments: str,
    correlation_id: str,
    criterion_id: UUID | None = None,
) -> dict[str, Any]:
    require(principal, "assessments.score")
    attempt = _attempt_for_principal(session, principal, attempt_id)
    if attempt["state"] not in {"submitted", "evaluating", "evaluated"}:
        raise Conflict("the attempt is not ready for a manual score")
    item = _one(
        session,
        "SELECT * FROM attempt_items WHERE id = :id AND attempt_id = :attempt_id",
        {"id": item_id, "attempt_id": attempt_id},
    )
    if item is None:
        raise NotFound("item not found")
    if criterion_id is None:
        matches = _all(
            session,
            """
            SELECT * FROM evaluation_criteria
            WHERE challenge_version_id = :version_id AND strategy_key = 'manual_rubric'
            ORDER BY key
            """,
            {"version_id": item["challenge_version_id"]},
        )
        if not matches:
            raise NotFound("rubric not found")
        if len(matches) > 1:
            raise ValidationFailed(
                "criterionId is required when the item has more than one rubric row",
                errors=[{"field": "/criterionId", "code": "required", "message": "criterionId is required"}],
            )
        criterion = matches[0]
    else:
        found = _one(
            session,
            """
            SELECT * FROM evaluation_criteria
            WHERE id = :id AND challenge_version_id = :version_id AND strategy_key = 'manual_rubric'
            """,
            {"id": criterion_id, "version_id": item["challenge_version_id"]},
        )
        if found is None:
            raise NotFound("rubric not found")
        criterion = found
    maximum = Decimal(str(criterion["max_score"]))
    if score < 0 or score > maximum:
        raise ValidationFailed("score is outside the criterion range")
    review_id = uuid7()
    stored = (
        session.execute(
            text(
                """
                INSERT INTO manual_reviews (
                  id, attempt_item_id, criterion_id, organization_id, reviewer_user_id, score, comments, rubric
                ) VALUES (
                  :id, :item_id, :criterion_id, :organization_id, :reviewer_id, :score, :comments, CAST(:rubric AS jsonb)
                )
                RETURNING created_at
                """
            ),
            {
                "id": review_id,
                "item_id": item_id,
                "criterion_id": criterion["id"],
                "organization_id": attempt["organization_id"],
                "reviewer_id": principal["user_id"],
                "score": score,
                "comments": comments,
                "rubric": json.dumps({"score": str(score)}),
            },
        )
        .mappings()
        .one()
    )
    recompute_scores(session, attempt_id)
    ensure_draft_report(session, attempt_id)
    audit(
        session,
        organization_id=attempt["organization_id"],
        actor_user_id=principal["user_id"],
        action="attempt.scored",
        resource_type="attempt_item",
        resource_id=str(item_id),
        correlation_id=correlation_id,
    )
    return {
        "attemptId": str(attempt_id),
        "itemId": str(item_id),
        "criterionId": str(criterion["id"]),
        "reviewId": str(review_id),
        "reviewerUserId": str(principal["user_id"]),
        "score": score,
        "comments": comments,
        "createdAt": stored["created_at"].isoformat(),
    }


def _describe_follow_up_note(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "attemptId": str(row["attempt_id"]),
        "authorUserId": str(row["author_user_id"]),
        "body": row["body"],
        "createdAt": row["created_at"].isoformat(),
    }


def list_follow_up_notes(session: Session, principal: dict[str, Any], attempt_id: UUID) -> dict[str, Any]:
    require_any(principal, ("assessments.score", "assessments.monitor"))
    if principal.get("candidate_id"):
        raise PermissionDenied("follow-up notes are not available to a candidate")
    attempt = _attempt_for_principal(session, principal, attempt_id)
    rows = _all(
        session,
        """
        SELECT id, attempt_id, author_user_id, body, created_at
        FROM attempt_follow_up_notes
        WHERE attempt_id = :attempt_id
        ORDER BY created_at, id
        """,
        {"attempt_id": attempt_id},
    )
    return {"attemptId": str(attempt["id"]), "data": [_describe_follow_up_note(row) for row in rows]}


def add_follow_up_note(
    session: Session,
    principal: dict[str, Any],
    *,
    attempt_id: UUID,
    body: str,
    correlation_id: str,
) -> dict[str, Any]:
    require(principal, "assessments.score")
    if principal.get("candidate_id"):
        raise PermissionDenied("follow-up notes are not available to a candidate")
    attempt = _attempt_for_principal(session, principal, attempt_id)
    if attempt["state"] not in {"submitted", "evaluating", "evaluated"}:
        raise Conflict("the attempt is not ready for a follow-up note")
    stored_body = reject_html(body, field="/body")
    note_id = uuid7()
    stored = (
        session.execute(
            text(
                """
                INSERT INTO attempt_follow_up_notes (
                  id, organization_id, attempt_id, author_user_id, body
                ) VALUES (
                  :id, :organization_id, :attempt_id, :author_user_id, :body
                )
                RETURNING id, attempt_id, author_user_id, body, created_at
                """
            ),
            {
                "id": note_id,
                "organization_id": attempt["organization_id"],
                "attempt_id": attempt_id,
                "author_user_id": principal["user_id"],
                "body": stored_body,
            },
        )
        .mappings()
        .one()
    )
    audit(
        session,
        organization_id=attempt["organization_id"],
        actor_user_id=principal["user_id"],
        action="attempt.note_added",
        resource_type="attempt",
        resource_id=str(attempt_id),
        correlation_id=correlation_id,
    )
    return _describe_follow_up_note(dict(stored))


REPORT_STATEMENT = "A person is responsible for any employment decision. This report is evidence, not a hiring rank."
SKILL_LISTING_STATEMENT = (
    "Strengths and weaknesses list higher- and lower-scoring skills from the published scores. They are descriptive and are not a hiring rank."
)
DEFAULT_SKILL_LISTING_THRESHOLD = Decimal("50")


def _require_complete_manual_scores(session: Session, attempt_id: UUID) -> dict[str, Any]:
    attempt = _one(session, "SELECT * FROM attempts WHERE id = :id", {"id": attempt_id})
    if attempt is None:
        raise NotFound("attempt not found")
    items = _all(session, "SELECT * FROM attempt_items WHERE attempt_id = :id", {"id": attempt_id})
    for item in items:
        criteria = _all(
            session,
            """
            SELECT id, required, strategy_key FROM evaluation_criteria
            WHERE challenge_version_id = :id AND strategy_key = 'manual_rubric' AND required = true
            """,
            {"id": item["challenge_version_id"]},
        )
        for criterion in criteria:
            review = _one(
                session,
                """
                SELECT id FROM manual_reviews
                WHERE attempt_item_id = :item_id AND criterion_id = :criterion_id
                """,
                {"item_id": item["id"], "criterion_id": criterion["id"]},
            )
            if review is None:
                raise ManualScoreMissing("a required manual criterion is unscored")
    if attempt["score_total"] is None:
        raise ManualScoreMissing("the attempt score is incomplete")
    return attempt


def _skill_listing_threshold(session: Session, attempt: dict[str, Any]) -> Decimal:
    assignment = _one(session, "SELECT event_id FROM assignments WHERE id = :id", {"id": attempt["assignment_id"]})
    if assignment is None:
        return DEFAULT_SKILL_LISTING_THRESHOLD
    event = _one(session, "SELECT assessment_id FROM assessment_events WHERE id = :id", {"id": assignment["event_id"]})
    if event is None:
        return DEFAULT_SKILL_LISTING_THRESHOLD
    assessment = _one(
        session,
        "SELECT passing_threshold_percent FROM assessments WHERE id = :id",
        {"id": event["assessment_id"]},
    )
    if assessment is None or assessment["passing_threshold_percent"] is None:
        return DEFAULT_SKILL_LISTING_THRESHOLD
    return Decimal(str(assessment["passing_threshold_percent"]))


def _skill_listings(skill_groups: list[dict[str, Any]], threshold: Decimal) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    strengths: list[dict[str, Any]] = []
    weaknesses: list[dict[str, Any]] = []
    for group in skill_groups:
        max_score = Decimal(str(group["maxScore"]))
        if max_score <= 0:
            continue
        ratio = (Decimal(str(group["score"])) / max_score) * Decimal("100")
        row = {
            "skillKey": group["skillKey"],
            "skillName": group["skillName"],
            "score": group["score"],
            "maxScore": group["maxScore"],
        }
        if ratio >= threshold:
            strengths.append(row)
        else:
            weaknesses.append(row)
    return strengths, weaknesses


def _official_reviews(session: Session, attempt_id: UUID) -> list[dict[str, Any]]:
    items = _all(session, "SELECT id, challenge_version_id FROM attempt_items WHERE attempt_id = :id", {"id": attempt_id})
    official: list[dict[str, Any]] = []
    for item in items:
        reviews = _all(
            session,
            """
            SELECT id, criterion_id, comments, created_at
            FROM manual_reviews
            WHERE attempt_item_id = :item_id
            ORDER BY created_at, id
            """,
            {"item_id": item["id"]},
        )
        latest: dict[str, dict[str, Any]] = {}
        for review in reviews:
            latest[str(review["criterion_id"])] = review
        for criterion_id, review in latest.items():
            criterion = _one(
                session,
                "SELECT key FROM evaluation_criteria WHERE id = :id",
                {"id": criterion_id},
            )
            official.append(
                {
                    "reviewId": str(review["id"]),
                    "itemId": str(item["id"]),
                    "criterionKey": criterion["key"] if criterion else "",
                    "comments": review["comments"] or "",
                }
            )
    return official


def _published_comments(session: Session, attempt_id: UUID, included_review_ids: list[str]) -> list[dict[str, Any]]:
    official = {row["reviewId"]: row for row in _official_reviews(session, attempt_id)}
    unknown = [review_id for review_id in included_review_ids if review_id not in official]
    if unknown:
        raise ValidationFailed(
            "included comments must be official reviews on this attempt",
            errors=[{"field": "/includedReviewIds", "code": "invalid", "message": "unknown or unofficial review"}],
        )
    published = []
    for review_id in included_review_ids:
        row = official[review_id]
        if not str(row["comments"]).strip():
            raise ValidationFailed(
                "an included comment cannot be empty",
                errors=[{"field": "/includedReviewIds", "code": "empty", "message": "empty comment"}],
            )
        published.append(row)
    return published


def _report_snapshot(
    session: Session,
    attempt: dict[str, Any],
    *,
    included_review_ids: list[str] | None = None,
) -> dict[str, Any]:
    items = _all(session, "SELECT * FROM attempt_items WHERE attempt_id = :id ORDER BY position", {"id": attempt["id"]})
    projected = []
    skill_groups: dict[str, dict[str, Any]] = {}
    for item in items:
        skills = _all(
            session,
            """
            SELECT s.key, s.name
            FROM challenge_version_skills cvs
            JOIN skills s ON s.id = cvs.skill_id
            WHERE cvs.challenge_version_id = :id
            ORDER BY s.key
            """,
            {"id": item["challenge_version_id"]},
        )
        criteria = _all(
            session,
            """
            SELECT id, key, max_score, strategy_key FROM evaluation_criteria
            WHERE challenge_version_id = :id AND strategy_key <> 'ai_advisory'
            ORDER BY key
            """,
            {"id": item["challenge_version_id"]},
        )
        rows = []
        for criterion in criteria:
            if criterion["strategy_key"] == "manual_rubric":
                scored = _one(
                    session,
                    """
                    SELECT score FROM manual_reviews
                    WHERE attempt_item_id = :item_id AND criterion_id = :criterion_id
                    ORDER BY created_at DESC LIMIT 1
                    """,
                    {"item_id": item["id"], "criterion_id": criterion["id"]},
                )
            else:
                scored = _one(
                    session,
                    """
                    SELECT score FROM evaluations
                    WHERE attempt_item_id = :item_id AND criterion_id = :criterion_id
                      AND official = true AND state = 'succeeded'
                    ORDER BY created_at DESC LIMIT 1
                    """,
                    {"item_id": item["id"], "criterion_id": criterion["id"]},
                )
            criterion_score = None if scored is None or scored["score"] is None else float(scored["score"])
            criterion_max = float(criterion["max_score"])
            rows.append(
                {
                    "criterionKey": criterion["key"],
                    "score": criterion_score,
                    "maxScore": criterion_max,
                    "strategyKey": criterion["strategy_key"],
                    "skills": [skill["key"] for skill in skills],
                }
            )
            for skill in skills:
                group = skill_groups.setdefault(
                    skill["key"],
                    {"skillKey": skill["key"], "skillName": skill["name"], "score": 0.0, "maxScore": 0.0, "criteria": []},
                )
                if criterion_score is not None:
                    group["score"] += criterion_score
                group["maxScore"] += criterion_max
                group["criteria"].append(
                    {
                        "itemId": str(item["id"]),
                        "criterionKey": criterion["key"],
                        "score": criterion_score,
                        "maxScore": criterion_max,
                    }
                )
        projected.append(
            {
                "itemId": str(item["id"]),
                "score": None if item["score"] is None else float(item["score"]),
                "criteria": rows,
            }
        )
    grouped = [skill_groups[key] for key in sorted(skill_groups)]
    strengths, weaknesses = _skill_listings(grouped, _skill_listing_threshold(session, attempt))
    snapshot = {
        "scoreTotal": float(attempt["score_total"]),
        "scoreMax": float(attempt["score_max"]),
        "statement": REPORT_STATEMENT,
        "items": projected,
        "skillGroups": grouped,
        "strengths": strengths,
        "weaknesses": weaknesses,
        "skillListing": SKILL_LISTING_STATEMENT,
        "comments": _published_comments(session, attempt["id"], included_review_ids or []),
    }
    encoded = json.dumps(snapshot)
    if "correctOptionIds" in encoded:
        raise RuntimeError("report snapshot leaked an answer key")
    return snapshot


def ensure_draft_report(session: Session, attempt_id: UUID) -> None:
    attempt = _one(session, "SELECT * FROM attempts WHERE id = :id", {"id": attempt_id})
    if attempt is None or attempt["score_total"] is None:
        return
    existing = _one(session, "SELECT id, state FROM reports WHERE attempt_id = :id", {"id": attempt_id})
    if existing and existing["state"] == "published":
        return
    snapshot = _report_snapshot(session, attempt)
    if existing:
        session.execute(
            text("UPDATE reports SET snapshot = CAST(:snapshot AS jsonb) WHERE id = :id AND state = 'draft'"),
            {"id": existing["id"], "snapshot": json.dumps(snapshot)},
        )
        return
    session.execute(
        text(
            """
            INSERT INTO reports (id, attempt_id, organization_id, candidate_id, state, snapshot)
            VALUES (:id, :attempt_id, :organization_id, :candidate_id, 'draft', CAST(:snapshot AS jsonb))
            """
        ),
        {
            "id": uuid7(),
            "attempt_id": attempt_id,
            "organization_id": attempt["organization_id"],
            "candidate_id": attempt["candidate_id"],
            "snapshot": json.dumps(snapshot),
        },
    )


def publish_report(
    session: Session,
    principal: dict[str, Any],
    attempt_id: UUID,
    correlation_id: str,
    included_review_ids: list[str] | None = None,
) -> dict[str, Any]:
    require(principal, "reports.publish")
    _attempt_for_principal(session, principal, attempt_id)
    attempt = _require_complete_manual_scores(session, attempt_id)
    existing = _one(session, "SELECT id, state FROM reports WHERE attempt_id = :id", {"id": attempt_id})
    if existing and existing["state"] == "published":
        return {"reportId": str(existing["id"]), "state": "published", "replayed": True}
    report_id = existing["id"] if existing else uuid7()
    snapshot = _report_snapshot(session, attempt, included_review_ids=included_review_ids or [])
    if existing:
        session.execute(
            text(
                """
                UPDATE reports
                SET state = 'published', snapshot = CAST(:snapshot AS jsonb), published_at = now(), published_by = :user_id
                WHERE id = :id
                """
            ),
            {"id": report_id, "snapshot": json.dumps(snapshot), "user_id": principal["user_id"]},
        )
    else:
        session.execute(
            text(
                """
                INSERT INTO reports (
                  id, attempt_id, organization_id, candidate_id, state, snapshot, published_at, published_by
                ) VALUES (
                  :id, :attempt_id, :organization_id, :candidate_id, 'published',
                  CAST(:snapshot AS jsonb), now(), :user_id
                )
                """
            ),
            {
                "id": report_id,
                "attempt_id": attempt_id,
                "organization_id": attempt["organization_id"],
                "candidate_id": attempt["candidate_id"],
                "snapshot": json.dumps(snapshot),
                "user_id": principal["user_id"],
            },
        )
    audit(
        session,
        organization_id=attempt["organization_id"],
        actor_user_id=principal["user_id"],
        action="report.published",
        resource_type="report",
        resource_id=str(report_id),
        correlation_id=correlation_id,
    )
    _enqueue_report_mail(session, attempt, report_id)
    return {"reportId": str(report_id), "state": "published", "snapshot": snapshot}


def _enqueue_report_mail(session: Session, attempt: dict[str, Any], report_id: UUID) -> None:
    candidate = _one(session, "SELECT email FROM candidates WHERE id = :id", {"id": attempt["candidate_id"]})
    if candidate is None or not candidate["email"]:
        return
    organization = _one(session, "SELECT name FROM organizations WHERE id = :id", {"id": attempt["organization_id"]})
    assignment = _one(session, "SELECT event_id FROM assignments WHERE id = :id", {"id": attempt["assignment_id"]})
    event = _one(session, "SELECT assessment_id FROM assessment_events WHERE id = :id", {"id": assignment["event_id"]}) if assignment else None
    assessment = _one(session, "SELECT title FROM assessments WHERE id = :id", {"id": event["assessment_id"]}) if event else None
    notification_id = uuid7()
    payload = {
        "organizationName": organization["name"] if organization else "",
        "assessmentTitle": assessment["title"] if assessment else "",
        "reportId": str(report_id),
    }
    session.execute(
        text(
            """
            INSERT INTO notifications (
              id, organization_id, candidate_id, recipient, channel, template_key, payload, state
            ) VALUES (
              :id, :organization_id, :candidate_id, :recipient, 'email', 'report_published', CAST(:payload AS jsonb), 'pending'
            )
            """
        ),
        {
            "id": notification_id,
            "organization_id": attempt["organization_id"],
            "candidate_id": attempt["candidate_id"],
            "recipient": candidate["email"],
            "payload": json.dumps(payload),
        },
    )
    session.execute(
        text(
            """
            INSERT INTO outbox_messages (id, organization_id, event_type, payload)
            VALUES (:id, :organization_id, 'notification.report_published', CAST(:payload AS jsonb))
            """
        ),
        {
            "id": uuid7(),
            "organization_id": attempt["organization_id"],
            "payload": json.dumps(
                {
                    "notificationId": str(notification_id),
                    "candidateId": str(attempt["candidate_id"]),
                    "recipient": candidate["email"],
                    "organizationName": payload["organizationName"],
                    "assessmentTitle": payload["assessmentTitle"],
                    "reportId": str(report_id),
                }
            ),
        },
    )


def read_report(session: Session, principal: dict[str, Any], attempt_id: UUID) -> dict[str, Any]:
    require(principal, "reports.read")
    attempt = _attempt_for_principal(session, principal, attempt_id)
    report = _one(session, "SELECT * FROM reports WHERE attempt_id = :id", {"id": attempt_id})
    if report is None:
        raise NotFound("report not found")
    if principal.get("candidate_id"):
        if report["state"] != "published" or report["candidate_id"] != principal["candidate_id"]:
            raise NotFound("report not found")
    return {
        "attemptId": str(attempt["id"]),
        "state": report["state"],
        "snapshot": report["snapshot"],
    }


def _csv_figure(value: Any) -> str:
    return "" if value is None else str(value)


def report_csv(session: Session, principal: dict[str, Any], attempt_id: UUID) -> str:
    report = read_report(session, principal, attempt_id)
    if report["state"] != "published":
        raise NotFound("report not found")
    snapshot = report["snapshot"]
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["attemptId", "scoreTotal", "scoreMax", "itemId", "itemScore", "criterionKey", "score", "maxScore", "skills", "comments"])
    included = {(str(row.get("itemId", "")), str(row.get("criterionKey", ""))): str(row.get("comments", "")) for row in snapshot.get("comments") or []}
    for item in snapshot.get("items") or []:
        criteria = item.get("criteria") or [{}]
        for criterion in criteria:
            skills = criterion.get("skills") or []
            writer.writerow(
                [
                    str(report["attemptId"]),
                    _csv_figure(snapshot.get("scoreTotal")),
                    _csv_figure(snapshot.get("scoreMax")),
                    str(item.get("itemId", "")),
                    _csv_figure(item.get("score")),
                    str(criterion.get("criterionKey", "")),
                    _csv_figure(criterion.get("score")),
                    _csv_figure(criterion.get("maxScore")),
                    ";".join(str(skill) for skill in skills),
                    included.get((str(item.get("itemId", "")), str(criterion.get("criterionKey", ""))), ""),
                ]
            )
    body = buffer.getvalue()
    if "correctOptionIds" in body or "hiddenTests" in body:
        raise RuntimeError("report csv leaked an answer key")
    return body


def erase_candidate(session: Session, principal: dict[str, Any], candidate_id: UUID, correlation_id: str) -> dict[str, Any]:
    from skillforge.candidates.deletion import request_deletion

    body, _status = request_deletion(session, principal, candidate_id, correlation_id)
    return body


def export_candidate(session: Session, principal: dict[str, Any], candidate_id: UUID, correlation_id: str) -> dict[str, Any]:
    require(principal, "candidates.export")
    if principal["candidate_id"] and principal["candidate_id"] != candidate_id:
        raise NotFound("candidate not found")
    candidate = _one(
        session,
        "SELECT id, organization_id, email, display_name, status FROM candidates WHERE id = :id",
        {"id": candidate_id},
    )
    if candidate is None:
        raise NotFound("candidate not found")
    assignments = _all(
        session,
        """
        SELECT id, event_id, status, accommodation_seconds
        FROM assignments WHERE candidate_id = :id
        ORDER BY created_at, id
        """,
        {"id": candidate_id},
    )
    submissions = _all(
        session,
        """
        SELECT submissions.attempt_item_id, submissions.submitted_at, submissions.payload, attempt_items.attempt_id
        FROM submissions
        JOIN attempt_items ON attempt_items.id = submissions.attempt_item_id
        WHERE submissions.candidate_id = :id AND submissions.is_final
        ORDER BY submissions.submitted_at, submissions.id
        """,
        {"id": candidate_id},
    )
    reports = _all(
        session,
        """
        SELECT attempt_id, snapshot FROM reports
        WHERE candidate_id = :id AND state = 'published'
        ORDER BY published_at, id
        """,
        {"id": candidate_id},
    )
    body = {
        "candidate": {
            "id": str(candidate["id"]),
            "email": candidate["email"],
            "displayName": candidate["display_name"],
            "status": candidate["status"],
        },
        "assignments": [
            {
                "id": str(item["id"]),
                "eventId": str(item["event_id"]),
                "status": item["status"],
                "accommodationSeconds": item["accommodation_seconds"],
            }
            for item in assignments
        ],
        "submissions": [
            {
                "attemptId": str(item["attempt_id"]),
                "itemId": str(item["attempt_item_id"]),
                "submittedAt": item["submitted_at"].isoformat(),
                "payload": item["payload"],
            }
            for item in submissions
        ],
        "publishedScores": [
            {
                "attemptId": str(item["attempt_id"]),
                "scoreTotal": (item["snapshot"] or {}).get("scoreTotal"),
                "scoreMax": (item["snapshot"] or {}).get("scoreMax"),
                "snapshot": item["snapshot"],
            }
            for item in reports
        ],
    }
    encoded = json.dumps(body)
    if "correctOptionIds" in encoded or "hiddenTests" in encoded:
        raise RuntimeError("candidate export leaked an answer key")
    audit(
        session,
        organization_id=candidate["organization_id"],
        actor_user_id=principal["user_id"],
        action="candidate.export",
        resource_type="candidate",
        resource_id=str(candidate_id),
        correlation_id=correlation_id,
    )
    return body


def set_observation(session: Session, principal: dict[str, Any], attempt_id: UUID, enabled: bool) -> dict[str, Any]:
    require(principal, "workspaces.observe")
    attempt = _attempt_for_principal(session, principal, attempt_id)
    session.execute(
        text("UPDATE attempts SET observation_enabled = :enabled, updated_at = now() WHERE id = :id"),
        {"id": attempt["id"], "enabled": enabled},
    )
    return {"attemptId": str(attempt_id), "observationEnabled": enabled}


def open_observation(session: Session, principal: dict[str, Any], attempt_id: UUID) -> dict[str, Any]:
    require(principal, "workspaces.observe")
    attempt = _attempt_for_principal(session, principal, attempt_id)
    if not attempt["observation_enabled"]:
        raise Conflict("observation is closed until the candidate-visible flag is on")
    return {"attemptId": str(attempt_id), "observer": str(principal["user_id"]), "disclosed": True}


def request_workspace(session: Session, principal: dict[str, Any], attempt_id: UUID, spec: dict[str, Any]) -> dict[str, Any]:
    if not get_settings().execution_enabled:
        raise NotFound("execution is disabled")
    require(principal, "attempts.take")
    validate_workspace_spec(spec)
    attempt = _attempt_for_principal(session, principal, attempt_id)
    current = _one(session, "SELECT id, state FROM workspaces WHERE attempt_id = :id", {"id": attempt_id})
    if current:
        return {"workspaceId": str(current["id"]), "state": current["state"]}
    workspace_id = uuid7()
    session.execute(
        text(
            """
            INSERT INTO workspaces (id, organization_id, attempt_id, provider_key, state)
            VALUES (:id, :organization_id, :attempt_id, 'container', 'requested')
            """
        ),
        {"id": workspace_id, "organization_id": attempt["organization_id"], "attempt_id": attempt_id},
    )
    return {"workspaceId": str(workspace_id), "state": "requested"}


def move_workspace(session: Session, workspace_id: UUID, target: str, organization_id: UUID) -> str:
    apply_context(session, organization_id=str(organization_id), user_id=None, candidate_id=None, platform_admin=False)
    row = _one(session, "SELECT state FROM workspaces WHERE id = :id", {"id": workspace_id})
    if row is None:
        raise NotFound("workspace not found")
    target = transition_workspace(row["state"], target)
    session.execute(
        text("UPDATE workspaces SET state = :state, updated_at = now() WHERE id = :id"),
        {"id": workspace_id, "state": target},
    )
    return target

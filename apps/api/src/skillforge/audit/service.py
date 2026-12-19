"""Write, list, and verify the organization audit chain."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from skillforge.audit.actions import ACTIONS, FORBIDDEN_KEYS
from skillforge.db import apply_context
from skillforge.errors import NotFound, ValidationFailed
from skillforge.ids import canonical_hash, uuid7
from skillforge.services import require, require_any

GENESIS = "0" * 64
HASH_VERSION = 2
VERIFY_LIMIT = 100_000


def _canonical(payload: dict[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def hash_v1(*, prev: str, action: str, resource_type: str, resource_id: str, metadata: dict[str, Any]) -> str:
    body = json.dumps(
        {
            "prev": prev,
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "metadata": metadata or {},
        },
        sort_keys=True,
        default=str,
    )
    return canonical_hash(body)


def hash_v2(row: dict[str, Any]) -> str:
    occurred = row["occurred_at"]
    if isinstance(occurred, datetime):
        occurred_at = occurred.astimezone(UTC).isoformat()
    else:
        occurred_at = str(occurred)
    return canonical_hash(
        _canonical(
            {
                "v": 2,
                "seq": int(row["seq"]),
                "prev": row["prev_hash"],
                "id": str(row["id"]),
                "organization_id": str(row["organization_id"]) if row["organization_id"] else None,
                "actor_user_id": str(row["actor_user_id"]) if row["actor_user_id"] else None,
                "action": row["action"],
                "resource_type": row["resource_type"],
                "resource_id": row["resource_id"],
                "correlation_id": row["correlation_id"],
                "occurred_at": occurred_at,
                "metadata": row["metadata"] or {},
            }
        )
    )


def _allowed_value(value: Any) -> bool:
    if value is None or isinstance(value, (str, int, float, bool)):
        return True
    if isinstance(value, list) and len(value) <= 20:
        return all(item is None or isinstance(item, (str, int, float, bool)) for item in value)
    return False


def validate_event(action: str, metadata: dict[str, Any] | None) -> dict[str, Any]:
    allowed = ACTIONS.get(action)
    if allowed is None:
        raise ValidationFailed("unregistered audit action")
    payload = metadata or {}
    unknown = [key for key in payload if key not in allowed or key in FORBIDDEN_KEYS]
    if unknown:
        raise ValidationFailed("unregistered audit metadata")
    if not all(_allowed_value(value) for value in payload.values()):
        raise ValidationFailed("audit metadata must be scalars")
    return payload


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
    payload = validate_event(action, metadata)
    locked = (
        session.execute(
            text("SELECT seq, event_hash FROM skillforge_lock_audit_head(:organization_id)"),
            {"organization_id": organization_id},
        )
        .mappings()
        .one()
    )
    event_id = uuid7()
    occurred_at = datetime.now(UTC)
    seq = int(locked["seq"]) + 1
    prev = locked["event_hash"] or GENESIS
    row = {
        "id": event_id,
        "organization_id": organization_id,
        "actor_user_id": actor_user_id,
        "action": action,
        "resource_type": resource_type,
        "resource_id": resource_id,
        "correlation_id": correlation_id,
        "occurred_at": occurred_at,
        "metadata": payload,
        "prev_hash": prev,
        "seq": seq,
    }
    event_hash = hash_v2(row)
    session.execute(
        text(
            """
            SELECT skillforge_append_audit(
              :id, :organization_id, :actor_user_id, :action, :resource_type, :resource_id,
              :correlation_id, :occurred_at, CAST(:metadata AS jsonb), :seq, :prev_hash, :event_hash, :hash_version
            )
            """
        ),
        {
            "id": event_id,
            "organization_id": organization_id,
            "actor_user_id": actor_user_id,
            "action": action,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "correlation_id": correlation_id,
            "occurred_at": occurred_at,
            "metadata": json.dumps(payload),
            "seq": seq,
            "prev_hash": prev,
            "event_hash": event_hash,
            "hash_version": HASH_VERSION,
        },
    )


def list_events(
    session: Session,
    principal: dict[str, Any],
    *,
    limit: int,
    cursor: str | None,
    action: str | None,
    resource_type: str | None,
    actor_user_id: UUID | None,
    occurred_from: datetime | None,
    occurred_to: datetime | None,
    organization_id: UUID | None = None,
) -> dict[str, Any]:
    require_any(principal, ("org.audit.read", "platform.audit.read"))
    if "org.audit.read" not in principal["permissions"]:
        if organization_id is None:
            raise ValidationFailed("organizationId is required")
        apply_context(
            session,
            organization_id=str(organization_id),
            user_id=str(principal["user_id"]),
            candidate_id=None,
            platform_admin=True,
        )
        found = session.execute(text("SELECT 1 FROM organizations WHERE id = :id"), {"id": organization_id}).first()
        if found is None:
            raise NotFound("not found")
    elif organization_id is not None and principal["organization_id"] != organization_id:
        raise NotFound("not found")
    if limit < 1 or limit > 100:
        raise ValidationFailed("limit must be between 1 and 100")
    params: dict[str, Any] = {
        "limit": limit + 1,
        "action": action,
        "resource_type": resource_type,
        "actor_user_id": actor_user_id,
        "occurred_from": occurred_from,
        "occurred_to": occurred_to,
        "cursor_seq": None,
    }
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
                WHERE (CAST(:action AS text) IS NULL OR event.action = CAST(:action AS text))
                  AND (CAST(:resource_type AS text) IS NULL OR event.resource_type = CAST(:resource_type AS text))
                  AND (CAST(:actor_user_id AS uuid) IS NULL OR event.actor_user_id = CAST(:actor_user_id AS uuid))
                  AND (CAST(:occurred_from AS timestamptz) IS NULL OR event.occurred_at >= CAST(:occurred_from AS timestamptz))
                  AND (CAST(:occurred_to AS timestamptz) IS NULL OR event.occurred_at <= CAST(:occurred_to AS timestamptz))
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


def verify_chain(session: Session, *, organization_id: UUID | None, from_seq: int | None = None) -> dict[str, Any]:
    rows = (
        session.execute(
            text(
                """
                SELECT * FROM audit_events
                WHERE organization_id IS NOT DISTINCT FROM :organization_id
                  AND (CAST(:from_seq AS bigint) IS NULL OR seq >= CAST(:from_seq AS bigint))
                ORDER BY seq
                LIMIT :limit
                """
            ),
            {"organization_id": organization_id, "from_seq": from_seq, "limit": VERIFY_LIMIT},
        )
        .mappings()
        .all()
    )
    previous_hash = GENESIS
    previous_seq = 0
    if rows and from_seq and int(rows[0]["seq"]) > 1:
        predecessor = (
            session.execute(
                text(
                    """
                SELECT seq, event_hash FROM audit_events
                WHERE organization_id IS NOT DISTINCT FROM :organization_id AND seq = :seq
                """
                ),
                {"organization_id": organization_id, "seq": int(rows[0]["seq"]) - 1},
            )
            .mappings()
            .first()
        )
        if predecessor is None:
            return {"verified": False, "checked": 0, "legacy": 0, "firstFailure": {"seq": int(rows[0]["seq"]), "reason": "missing predecessor"}}
        previous_hash = predecessor["event_hash"]
        previous_seq = int(predecessor["seq"])
    elif rows and int(rows[0]["seq"]) != 1 and from_seq is None:
        return {"verified": False, "checked": 0, "legacy": 0, "firstFailure": {"seq": int(rows[0]["seq"]), "reason": "seq gap"}}
    legacy = 0
    checked = 0
    for raw in rows:
        row = dict(raw)
        checked += 1
        seq = int(row["seq"])
        if seq != previous_seq + 1:
            return {"verified": False, "checked": checked, "legacy": legacy, "firstFailure": {"seq": seq, "reason": "seq gap"}}
        if row["prev_hash"] != previous_hash:
            return {"verified": False, "checked": checked, "legacy": legacy, "firstFailure": {"seq": seq, "reason": "prev hash mismatch"}}
        version = int(row["hash_version"])
        if version == 1:
            expected = hash_v1(
                prev=row["prev_hash"],
                action=row["action"],
                resource_type=row["resource_type"],
                resource_id=row["resource_id"],
                metadata=row["metadata"] or {},
            )
            legacy += 1
        elif version == 2:
            expected = hash_v2(row)
        else:
            return {"verified": False, "checked": checked, "legacy": legacy, "firstFailure": {"seq": seq, "reason": "unknown hash version"}}
        if expected != row["event_hash"]:
            return {"verified": False, "checked": checked, "legacy": legacy, "firstFailure": {"seq": seq, "reason": "event hash mismatch"}}
        previous_hash = row["event_hash"]
        previous_seq = seq
    return {"verified": True, "checked": checked, "legacy": legacy, "firstFailure": None}


def verify_organization(session: Session, principal: dict[str, Any], from_seq: int | None) -> dict[str, Any]:
    require(principal, "org.audit.read")
    if principal["organization_id"] is None:
        raise NotFound("not found")
    return verify_chain(session, organization_id=principal["organization_id"], from_seq=from_seq)

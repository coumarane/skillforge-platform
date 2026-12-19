"""Shared Idempotency-Key handling for the POSTs listed in API_DESIGN."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from skillforge.db import apply_context
from skillforge.errors import SkillForgeError, ValidationFailed

TTL = timedelta(hours=24)
MAX_KEY_LENGTH = 255


class IdempotencyKeyReuse(SkillForgeError):
    status = 422
    type = "urn:skillforge:problem:idempotency-key-reuse"
    title = "Idempotency key reused"


def request_hash(method: str, path: str, body: Any) -> str:
    canonical = json.dumps(
        {"method": method, "path": path, "body": body},
        sort_keys=True,
        separators=(",", ":"),
        default=str,
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def _restore_actor_context(session: Session, actor: dict[str, Any]) -> None:
    apply_context(
        session,
        organization_id=str(actor["organization_id"]) if actor.get("organization_id") else None,
        user_id=str(actor["user_id"]) if actor.get("user_id") else None,
        candidate_id=str(actor["candidate_id"]) if actor.get("candidate_id") else None,
        platform_admin=bool(actor.get("platform_admin")),
    )


def _stored_response(value: Any) -> dict[str, Any]:
    if isinstance(value, str):
        loaded = json.loads(value)
        if not isinstance(loaded, dict):
            raise TypeError("stored idempotency response must be an object")
        return loaded
    return dict(value)


def replay_or_store(
    session: Session,
    actor: dict[str, Any],
    key: str | None,
    digest: str,
    compute: Callable[[], dict[str, Any]],
    status_code: int = 200,
) -> tuple[int, dict[str, Any]]:
    if not key:
        return status_code, compute()
    if len(key) > MAX_KEY_LENGTH:
        raise ValidationFailed("Idempotency-Key is too long")
    organization_id = actor.get("organization_id")
    user_id = actor.get("user_id")
    if not organization_id or not user_id:
        return status_code, compute()
    _restore_actor_context(session, actor)
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
        {"lock_key": f"{organization_id}:{key}"},
    )
    existing = (
        session.execute(
            text(
                """
                SELECT request_hash, status_code, response, expires_at
                FROM idempotency_keys
                WHERE organization_id = :organization_id AND key = :key
                """
            ),
            {"organization_id": organization_id, "key": key},
        )
        .mappings()
        .first()
    )
    now = datetime.now(UTC)
    if existing and existing["expires_at"] > now:
        if existing["request_hash"] != digest:
            raise IdempotencyKeyReuse("this Idempotency-Key was already used with a different request")
        return int(existing["status_code"]), _stored_response(existing["response"])
    if existing:
        session.execute(
            text("DELETE FROM idempotency_keys WHERE organization_id = :organization_id AND key = :key"),
            {"organization_id": organization_id, "key": key},
        )
    result = compute()
    _restore_actor_context(session, actor)
    try:
        session.execute(
            text(
                """
                INSERT INTO idempotency_keys (
                  organization_id, key, user_id, request_hash, status_code, response, expires_at
                ) VALUES (
                  :organization_id, :key, :user_id, :request_hash, :status_code, CAST(:response AS jsonb), :expires_at
                )
                """
            ),
            {
                "organization_id": organization_id,
                "key": key,
                "user_id": user_id,
                "request_hash": digest,
                "status_code": status_code,
                "response": json.dumps(result, default=str),
                "expires_at": now + TTL,
            },
        )
    except IntegrityError as exc:
        raise IdempotencyKeyReuse("this Idempotency-Key was already used with a different request") from exc
    return status_code, result

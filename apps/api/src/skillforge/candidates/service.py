"""Candidate profiles and job positions. Email stays out of logs."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from skillforge.errors import Conflict, NotFound, ValidationFailed
from skillforge.ids import uuid7
from skillforge.services import audit, require

POSITION_STATUSES = frozenset({"open", "closed"})
TRANSITIONS = {
    "invited": frozenset({"active", "withdrawn"}),
    "active": frozenset({"withdrawn", "archived"}),
    "withdrawn": frozenset({"archived"}),
}
BLOCKED_START = frozenset({"withdrawn", "archived", "deletion_pending", "deleted"})


def normalize_email(email: str) -> str:
    value = email.strip().lower()
    if "@" not in value or value.startswith("@") or value.endswith("@"):
        raise ValidationFailed("email is invalid", errors=[{"field": "/email", "code": "invalid_email", "message": "email is invalid"}])
    return value


def describe_candidate(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "email": row["email"],
        "displayName": row["display_name"],
        "jobPositionId": str(row["job_position_id"]) if row["job_position_id"] else None,
        "status": row["status"],
        "legalHold": row["legal_hold"],
        "createdAt": row["created_at"].isoformat(),
        "updatedAt": row["updated_at"].isoformat(),
    }


def describe_position(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "title": row["title"],
        "description": row["description"],
        "status": row["status"],
        "createdAt": row["created_at"].isoformat(),
        "updatedAt": row["updated_at"].isoformat(),
    }


def _one(session: Session, sql: str, params: dict[str, Any]) -> dict[str, Any] | None:
    row = session.execute(text(sql), params).mappings().first()
    return dict(row) if row is not None else None


def _position(session: Session, position_id: UUID) -> dict[str, Any]:
    row = _one(session, "SELECT * FROM job_positions WHERE id = :id", {"id": position_id})
    if row is None:
        raise NotFound("job position not found")
    return row


def list_candidates(
    session: Session,
    principal: dict[str, Any],
    *,
    limit: int,
    cursor: str | None,
    status: str | None,
    email: str | None = None,
) -> dict[str, Any]:
    require(principal, "candidates.read")
    if limit < 1 or limit > 100:
        raise ValidationFailed("limit must be between 1 and 100")
    params: dict[str, Any] = {"limit": limit + 1, "status": status, "email": normalize_email(email) if email else None}
    cursor_clause = ""
    if cursor:
        try:
            cursor_id = UUID(cursor)
        except ValueError as exc:
            raise ValidationFailed("cursor is invalid") from exc
        anchor = _one(session, "SELECT created_at, id FROM candidates WHERE id = :id", {"id": cursor_id})
        if anchor is None:
            raise ValidationFailed("cursor is invalid")
        cursor_clause = "AND (created_at, id) < (:created_at, :cursor_id)"
        params["created_at"] = anchor["created_at"]
        params["cursor_id"] = cursor_id
    rows = (
        session.execute(
            text(
                f"""
                SELECT * FROM candidates
                WHERE status <> 'deleted'
                  AND (CAST(:status AS text) IS NULL OR status = CAST(:status AS text))
                  AND (CAST(:email AS text) IS NULL OR email = CAST(:email AS text))
                  {cursor_clause}
                ORDER BY created_at DESC, id DESC
                LIMIT :limit
                """
            ),
            params,
        )
        .mappings()
        .all()
    )
    page = [dict(row) for row in rows[:limit]]
    next_cursor = str(page[-1]["id"]) if len(rows) > limit else None
    return {"data": [describe_candidate(row) for row in page], "page": {"nextCursor": next_cursor, "limit": limit}}


def get_candidate(session: Session, principal: dict[str, Any], candidate_id: UUID) -> dict[str, Any]:
    require(principal, "candidates.read")
    row = _one(session, "SELECT * FROM candidates WHERE id = :id AND status <> 'deleted'", {"id": candidate_id})
    if row is None:
        raise NotFound("candidate not found")
    return describe_candidate(row)


def create_candidate(
    session: Session,
    principal: dict[str, Any],
    *,
    email: str,
    display_name: str,
    job_position_id: UUID | None,
    correlation_id: str,
) -> dict[str, Any]:
    require(principal, "candidates.write")
    email = normalize_email(email)
    if job_position_id is not None:
        _position(session, job_position_id)
    candidate_id = uuid7()
    try:
        session.execute(
            text(
                """
                INSERT INTO candidates (id, organization_id, email, display_name, job_position_id, status)
                VALUES (:id, :organization_id, :email, :display_name, :job_position_id, 'invited')
                """
            ),
            {
                "id": candidate_id,
                "organization_id": principal["organization_id"],
                "email": email,
                "display_name": display_name,
                "job_position_id": job_position_id,
            },
        )
    except IntegrityError as exc:
        session.rollback()
        raise Conflict("a candidate with this email already exists") from exc
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action="candidate.create",
        resource_type="candidate",
        resource_id=str(candidate_id),
        correlation_id=correlation_id,
    )
    return get_candidate(session, principal, candidate_id)


def update_candidate(
    session: Session,
    principal: dict[str, Any],
    candidate_id: UUID,
    *,
    display_name: str | None,
    job_position_id: UUID | None,
    clear_position: bool,
    correlation_id: str,
) -> dict[str, Any]:
    require(principal, "candidates.write")
    row = _one(session, "SELECT * FROM candidates WHERE id = :id AND status <> 'deleted'", {"id": candidate_id})
    if row is None:
        raise NotFound("candidate not found")
    next_position = row["job_position_id"]
    if clear_position:
        next_position = None
    elif job_position_id is not None:
        _position(session, job_position_id)
        next_position = job_position_id
    session.execute(
        text(
            """
            UPDATE candidates
            SET display_name = COALESCE(:display_name, display_name),
                job_position_id = :job_position_id,
                updated_at = now()
            WHERE id = :id
            """
        ),
        {"id": candidate_id, "display_name": display_name, "job_position_id": next_position},
    )
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action="candidate.update",
        resource_type="candidate",
        resource_id=str(candidate_id),
        correlation_id=correlation_id,
    )
    return get_candidate(session, principal, candidate_id)


def transition_candidate(
    session: Session,
    principal: dict[str, Any],
    candidate_id: UUID,
    *,
    target: str,
    correlation_id: str,
) -> dict[str, Any]:
    require(principal, "candidates.write")
    row = _one(session, "SELECT * FROM candidates WHERE id = :id AND status <> 'deleted'", {"id": candidate_id})
    if row is None:
        raise NotFound("candidate not found")
    allowed = TRANSITIONS.get(row["status"], frozenset())
    if target not in allowed:
        raise Conflict("illegal candidate status transition")
    session.execute(
        text("UPDATE candidates SET status = :status, updated_at = now() WHERE id = :id"),
        {"id": candidate_id, "status": target},
    )
    action = "candidate.withdrawn" if target == "withdrawn" else "candidate.archived"
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action=action,
        resource_type="candidate",
        resource_id=str(candidate_id),
        correlation_id=correlation_id,
    )
    return get_candidate(session, principal, candidate_id)


def list_positions(session: Session, principal: dict[str, Any]) -> dict[str, Any]:
    require(principal, "candidates.read")
    rows = session.execute(text("SELECT * FROM job_positions ORDER BY created_at DESC, id DESC")).mappings().all()
    return {"data": [describe_position(dict(row)) for row in rows]}


def create_position(
    session: Session,
    principal: dict[str, Any],
    *,
    title: str,
    description: str,
    status: str,
    correlation_id: str,
) -> dict[str, Any]:
    require(principal, "candidates.write")
    if status not in POSITION_STATUSES:
        raise ValidationFailed("status is invalid", errors=[{"field": "/status", "code": "invalid_status", "message": "status is invalid"}])
    position_id = uuid7()
    session.execute(
        text(
            """
            INSERT INTO job_positions (id, organization_id, title, description, status)
            VALUES (:id, :organization_id, :title, :description, :status)
            """
        ),
        {
            "id": position_id,
            "organization_id": principal["organization_id"],
            "title": title,
            "description": description,
            "status": status,
        },
    )
    audit(
        session,
        organization_id=principal["organization_id"],
        actor_user_id=principal["user_id"],
        action="position.create",
        resource_type="job_position",
        resource_id=str(position_id),
        correlation_id=correlation_id,
    )
    return describe_position(_position(session, position_id))

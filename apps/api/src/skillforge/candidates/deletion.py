"""Asynchronous candidate deletion. Personal data is removed; audit keeps the candidate id only."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from skillforge.db import apply_context, session_factory
from skillforge.errors import Conflict, NotFound
from skillforge.ids import uuid7
from skillforge.services import audit, require

MAX_ATTEMPTS = 5
DELETION_EVENT = "candidate.deletion_requested"


def _one(session: Session, sql: str, params: dict[str, Any]) -> dict[str, Any] | None:
    row = session.execute(text(sql), params).mappings().first()
    return dict(row) if row is not None else None


def request_deletion(
    session: Session,
    principal: dict[str, Any],
    candidate_id: UUID,
    correlation_id: str,
) -> tuple[dict[str, Any], int]:
    require(principal, "candidates.delete")
    candidate = _one(session, "SELECT * FROM candidates WHERE id = :id", {"id": candidate_id})
    if candidate is None:
        raise NotFound("candidate not found")
    if candidate["status"] == "deleted":
        return {"candidateId": str(candidate_id), "status": "deleted"}, 200
    if candidate["legal_hold"]:
        raise Conflict("legal hold prevents deletion")
    if candidate["status"] == "deletion_pending":
        pending = _one(
            session,
            """
            SELECT id FROM outbox_messages
            WHERE event_type = :event_type
              AND payload ->> 'candidateId' = :candidate_id
              AND published_at IS NULL
            ORDER BY created_at
            LIMIT 1
            """,
            {"event_type": DELETION_EVENT, "candidate_id": str(candidate_id)},
        )
        existing_job = str(pending["id"]) if pending is not None else str(candidate_id)
        return {"jobId": existing_job, "candidateId": str(candidate_id), "status": "deletion_pending"}, 202
    job_id = uuid7()
    session.execute(
        text("UPDATE candidates SET status = 'deletion_pending', updated_at = now() WHERE id = :id"),
        {"id": candidate_id},
    )
    session.execute(
        text(
            """
            INSERT INTO outbox_messages (id, organization_id, event_type, payload)
            VALUES (:id, :organization_id, :event_type, CAST(:payload AS jsonb))
            """
        ),
        {
            "id": job_id,
            "organization_id": candidate["organization_id"],
            "event_type": DELETION_EVENT,
            "payload": json.dumps({"candidateId": str(candidate_id), "correlationId": correlation_id}),
        },
    )
    return {"jobId": str(job_id), "candidateId": str(candidate_id), "status": "deletion_pending"}, 202


def perform_deletion(session: Session, organization_id: UUID, candidate_id: UUID, correlation_id: str) -> bool:
    candidate = _one(session, "SELECT * FROM candidates WHERE id = :id", {"id": candidate_id})
    if candidate is None or str(candidate["organization_id"]) != str(organization_id):
        return False
    if candidate["status"] == "deleted":
        return True
    if candidate["legal_hold"]:
        return False
    session.execute(
        text(
            """
            UPDATE candidates
            SET email = NULL, display_name = NULL, status = 'deleted', updated_at = now()
            WHERE id = :id
            """
        ),
        {"id": candidate_id},
    )
    if candidate["user_id"] is not None:
        session.execute(
            text(
                """
                UPDATE users
                SET email = NULL, display_name = 'Deleted candidate', updated_at = now()
                WHERE id = :id AND issuer = 'urn:skillforge:invitation'
                """
            ),
            {"id": candidate["user_id"]},
        )
        session.execute(
            text("UPDATE sessions SET revoked_at = now() WHERE candidate_id = :id AND revoked_at IS NULL"),
            {"id": candidate_id},
        )
    session.execute(
        text("UPDATE attempt_items SET draft = '{}'::jsonb WHERE candidate_id = :id"),
        {"id": candidate_id},
    )
    session.execute(
        text("UPDATE submissions SET payload = '{}'::jsonb WHERE candidate_id = :id"),
        {"id": candidate_id},
    )
    existing = _one(
        session,
        "SELECT id FROM erasure_events WHERE organization_id = :organization_id AND subject_id = :subject_id",
        {"organization_id": organization_id, "subject_id": candidate_id},
    )
    if existing is None:
        session.execute(
            text(
                """
                INSERT INTO erasure_events (id, organization_id, subject_id)
                VALUES (:id, :organization_id, :subject_id)
                """
            ),
            {"id": uuid7(), "organization_id": organization_id, "subject_id": candidate_id},
        )
        audit(
            session,
            organization_id=organization_id,
            actor_user_id=None,
            action="candidate.erased",
            resource_type="candidate",
            resource_id=str(candidate_id),
            correlation_id=correlation_id,
            metadata={},
        )
    return True


def dispatch_deletions() -> int:
    session = session_factory()()
    deleted = 0
    try:
        rows = session.execute(text("SELECT * FROM skillforge_unpublished_deletions()")).mappings().all()
        for row in rows:
            payload = row["payload"]
            if isinstance(payload, str):
                payload = json.loads(payload)
            apply_context(
                session,
                organization_id=str(row["organization_id"]),
                user_id=None,
                candidate_id=None,
                platform_admin=False,
            )
            try:
                finished = perform_deletion(
                    session,
                    UUID(str(row["organization_id"])),
                    UUID(str(payload["candidateId"])),
                    str(payload.get("correlationId") or row["id"]),
                )
            except Exception:
                session.rollback()
                apply_context(
                    session,
                    organization_id=str(row["organization_id"]),
                    user_id=None,
                    candidate_id=None,
                    platform_admin=False,
                )
                attempts = int(row["attempts"]) + 1
                if attempts >= MAX_ATTEMPTS:
                    session.execute(
                        text(
                            """
                            UPDATE outbox_messages
                            SET attempts = :attempts, dead_lettered_at = now()
                            WHERE id = :id
                            """
                        ),
                        {"id": row["id"], "attempts": attempts},
                    )
                else:
                    session.execute(
                        text("UPDATE outbox_messages SET attempts = :attempts WHERE id = :id"),
                        {"id": row["id"], "attempts": attempts},
                    )
                session.commit()
                continue
            if not finished:
                session.rollback()
                continue
            session.execute(
                text("UPDATE outbox_messages SET published_at = now() WHERE id = :id"),
                {"id": row["id"]},
            )
            session.commit()
            deleted += 1
        return deleted
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def sweep_retention() -> int:
    """Queue deletion for candidates whose retention window has ended. Legal hold skips the row."""
    session = session_factory()()
    queued = 0
    try:
        rows = session.execute(text("SELECT * FROM skillforge_due_retention_candidates()")).mappings().all()
        for row in rows:
            apply_context(
                session,
                organization_id=str(row["organization_id"]),
                user_id=None,
                candidate_id=None,
                platform_admin=False,
            )
            candidate = _one(session, "SELECT * FROM candidates WHERE id = :id", {"id": row["id"]})
            if candidate is None or candidate["legal_hold"] or candidate["status"] in {"deleted", "deletion_pending"}:
                session.rollback()
                continue
            job_id = uuid7()
            session.execute(
                text("UPDATE candidates SET status = 'deletion_pending', updated_at = now() WHERE id = :id"),
                {"id": row["id"]},
            )
            session.execute(
                text(
                    """
                    INSERT INTO outbox_messages (id, organization_id, event_type, payload)
                    VALUES (:id, :organization_id, :event_type, CAST(:payload AS jsonb))
                    """
                ),
                {
                    "id": job_id,
                    "organization_id": row["organization_id"],
                    "event_type": DELETION_EVENT,
                    "payload": json.dumps({"candidateId": str(row["id"]), "correlationId": str(job_id)}),
                },
            )
            session.commit()
            queued += 1
        return queued
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

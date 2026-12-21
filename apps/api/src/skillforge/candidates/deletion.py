"""Asynchronous candidate deletion. Personal data is removed; audit keeps the candidate id only."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

from sqlalchemy import bindparam, text
from sqlalchemy.orm import Session

from skillforge import erasure_ledger
from skillforge.db import apply_context, session_factory
from skillforge.errors import Conflict, NotFound
from skillforge.ids import uuid7
from skillforge.logs import logger
from skillforge.outbox import DELETION, record_failure
from skillforge.services import audit, require

MAX_ATTEMPTS = DELETION.max_attempts
DELETION_EVENT = "candidate.deletion_requested"
NOTIFICATION_EVENTS = ("notification.invitation", "notification.report_published")
# Outcomes of one deletion run. Only "failed" is retried.
DELETED, ALREADY_DELETED, HELD, MISSING, STALE = "deleted", "already_deleted", "held", "missing", "stale"


def _queue(
    session: Session,
    *,
    organization_id: Any,
    candidate: dict[str, Any],
    correlation_id: str,
    source: str,
    actor: Any,
    previous_status: str | None = None,
) -> UUID:
    """Mark the candidate deletion_pending, write the outbox row and audit who asked. No name or email is stored."""
    job_id = uuid7()
    session.execute(
        text("UPDATE candidates SET status = 'deletion_pending', updated_at = now() WHERE id = :id"),
        {"id": candidate["id"]},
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
            "organization_id": organization_id,
            "event_type": DELETION_EVENT,
            "payload": json.dumps(
                {"candidateId": str(candidate["id"]), "correlationId": correlation_id, "previousStatus": previous_status or candidate["status"]}
            ),
        },
    )
    audit(
        session,
        organization_id=organization_id,
        actor_user_id=actor,
        action="candidate.deletion_requested",
        resource_type="candidate",
        resource_id=str(candidate["id"]),
        correlation_id=correlation_id,
        metadata={"source": source},
    )
    return job_id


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
              AND dead_lettered_at IS NULL
            ORDER BY created_at
            LIMIT 1
            """,
            {"event_type": DELETION_EVENT, "candidate_id": str(candidate_id)},
        )
        if pending is not None:
            return {"jobId": str(pending["id"]), "candidateId": str(candidate_id), "status": "deletion_pending"}, 202
        # The earlier job was dead-lettered: asking again queues a fresh one. The dead row stays as history.
        previous = _one(
            session,
            """
            SELECT payload ->> 'previousStatus' AS previous_status FROM outbox_messages
            WHERE event_type = :event_type AND payload ->> 'candidateId' = :candidate_id
            ORDER BY created_at DESC
            LIMIT 1
            """,
            {"event_type": DELETION_EVENT, "candidate_id": str(candidate_id)},
        )
        job_id = _queue(
            session,
            organization_id=candidate["organization_id"],
            candidate=candidate,
            correlation_id=correlation_id,
            source="retry",
            actor=principal["user_id"],
            previous_status=previous["previous_status"] if previous else None,
        )
        return {"jobId": str(job_id), "candidateId": str(candidate_id), "status": "deletion_pending"}, 202
    job_id = _queue(
        session,
        organization_id=candidate["organization_id"],
        candidate=candidate,
        correlation_id=correlation_id,
        source="request",
        actor=principal["user_id"],
    )
    return {"jobId": str(job_id), "candidateId": str(candidate_id), "status": "deletion_pending"}, 202


def perform_deletion(session: Session, organization_id: UUID, candidate_id: UUID, correlation_id: str) -> str:
    """Erase one candidate's personal data in the current organization. Safe to run twice, or twice at once.

    Removes name and email, drafts and submitted answers, reviewer comments and follow-up notes, published report
    comments, and the mail sent for this candidate. Scores stay, attached to an anonymous candidate.

    Every row is found through the candidate's immutable id and the organization (issue #247): notifications and
    outbox messages by candidate, assignment or report id, never by an email address. The row lock serializes
    concurrent runs; the second sees the candidate already deleted.
    """
    candidate = _one(
        session,
        "SELECT * FROM candidates WHERE id = :id AND organization_id = :organization_id FOR UPDATE",
        {"id": candidate_id, "organization_id": organization_id},
    )
    if candidate is None:
        return MISSING
    if candidate["status"] == "deleted":
        return ALREADY_DELETED
    if candidate["legal_hold"]:
        return HELD
    if candidate["status"] != "deletion_pending":
        # The job outlived its request: the status changed since, so it no longer authorizes an erasure.
        return STALE
    # Residue first, while the candidate is still pending: the function checks ownership itself and reads the
    # addresses from the candidate's own rows.
    session.execute(text("SELECT skillforge_erase_candidate_residue(:id)"), {"id": candidate_id})
    notification_ids = [
        str(value)
        for value in session.execute(
            text(
                """
                UPDATE notifications
                SET recipient = 'erased', payload = '{}'::jsonb,
                    state = CASE WHEN state = 'pending' THEN 'failed' ELSE state END
                WHERE candidate_id = :id AND organization_id = :organization_id
                RETURNING id
                """
            ),
            {"id": candidate_id, "organization_id": organization_id},
        ).scalars()
    ]
    # Unsent mail to this candidate is cancelled; sent mail keeps only its notification id. Messages written before
    # they named the candidate are found through their notification, assignment or report id.
    session.execute(
        text(
            """
            UPDATE outbox_messages
            SET payload = jsonb_build_object('notificationId', payload -> 'notificationId', 'erased', true),
                published_at = COALESCE(published_at, now())
            WHERE organization_id = :organization_id
              AND event_type IN :events
              AND (
                payload ->> 'candidateId' = :candidate
                OR payload ->> 'notificationId' IN :notifications
                OR payload ->> 'assignmentId' IN (
                  SELECT id::text FROM assignments WHERE candidate_id = :id AND organization_id = :organization_id
                )
                OR payload ->> 'reportId' IN (
                  SELECT id::text FROM reports WHERE candidate_id = :id AND organization_id = :organization_id
                )
              )
            """
        ).bindparams(bindparam("events", expanding=True), bindparam("notifications", expanding=True)),
        {
            "id": candidate_id,
            "candidate": str(candidate_id),
            "organization_id": organization_id,
            "events": list(NOTIFICATION_EVENTS),
            # An empty IN list must still be valid SQL; no notification id equals the nil UUID.
            "notifications": notification_ids or ["00000000-0000-0000-0000-000000000000"],
        },
    )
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
        # The invitation identity belongs to this candidate alone: its subject is the candidate id.
        session.execute(
            text(
                """
                UPDATE users
                SET email = NULL, display_name = 'Deleted candidate', updated_at = now()
                WHERE id = :id AND issuer = 'urn:skillforge:invitation' AND subject = :subject
                """
            ),
            {"id": candidate["user_id"], "subject": str(candidate_id)},
        )
    session.execute(
        text("UPDATE sessions SET revoked_at = now() WHERE candidate_id = :id AND revoked_at IS NULL"),
        {"id": candidate_id},
    )
    # An unused invitation link must not open a session for an erased candidate.
    session.execute(
        text(
            """
            UPDATE invitations SET revoked_at = now()
            WHERE assignment_id IN (SELECT id FROM assignments WHERE candidate_id = :id)
              AND used_at IS NULL AND revoked_at IS NULL
            """
        ),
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
    session.execute(
        text(
            """
            UPDATE manual_reviews SET comments = ''
            WHERE attempt_item_id IN (SELECT id FROM attempt_items WHERE candidate_id = :id)
            """
        ),
        {"id": candidate_id},
    )
    session.execute(
        text(
            """
            UPDATE reports SET snapshot = jsonb_set(snapshot, '{comments}', '[]'::jsonb)
            WHERE candidate_id = :id AND snapshot ? 'comments'
            """
        ),
        {"id": candidate_id},
    )
    inserted = session.execute(
        text(
            """
            INSERT INTO erasure_events (id, organization_id, subject_id)
            VALUES (:id, :organization_id, :subject_id)
            ON CONFLICT (organization_id, subject_id) DO NOTHING
            RETURNING id
            """
        ),
        {"id": uuid7(), "organization_id": organization_id, "subject_id": candidate_id},
    ).first()
    if inserted is not None:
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
    return DELETED


def _skip_held(session: Session, row: dict[str, Any], payload: dict[str, Any], correlation_id: str) -> None:
    """A legal hold placed after the request wins: restore the earlier status and close the job."""
    previous = payload.get("previousStatus")
    if previous not in {"invited", "active", "withdrawn", "archived"}:
        previous = "archived"
    session.execute(
        text("UPDATE candidates SET status = :status, updated_at = now() WHERE id = :id AND status = 'deletion_pending'"),
        {"id": payload["candidateId"], "status": previous},
    )
    audit(
        session,
        organization_id=row["organization_id"],
        actor_user_id=None,
        action="candidate.deletion_skipped",
        resource_type="candidate",
        resource_id=str(payload["candidateId"]),
        correlation_id=correlation_id,
        metadata={"reason": "legal_hold"},
    )


def dispatch_deletions() -> int:
    """Run due deletion jobs. Each job commits alone; a failure backs off and dead-letters after MAX_ATTEMPTS."""
    session = session_factory()()
    deleted = 0
    try:
        rows = session.execute(text("SELECT * FROM skillforge_unpublished_deletions()")).mappings().all()
        for row in rows:
            payload = row["payload"]
            if isinstance(payload, str):
                payload = json.loads(payload)
            correlation_id = str(payload.get("correlationId") or row["id"])

            def tenant(organization_id: Any = row["organization_id"]) -> None:
                apply_context(session, organization_id=str(organization_id), user_id=None, candidate_id=None, platform_admin=False)

            tenant()
            try:
                outcome = perform_deletion(session, UUID(str(row["organization_id"])), UUID(str(payload["candidateId"])), correlation_id)
                if outcome == HELD:
                    _skip_held(session, dict(row), payload, correlation_id)
                if outcome == DELETED:
                    # The ledger entry is written before the erasure commits: if it cannot be written, the erasure
                    # rolls back and retries, so no committed erasure lacks one (issue #248).
                    erasure_ledger.record(row["organization_id"], payload["candidateId"])
            except Exception as error:
                session.rollback()
                tenant()
                record_failure(session, row=dict(row), event_type=DELETION_EVENT, policy=DELETION, error=error)
                session.commit()
                continue
            if outcome == STALE:
                audit(
                    session,
                    organization_id=row["organization_id"],
                    actor_user_id=None,
                    action="candidate.deletion_skipped",
                    resource_type="candidate",
                    resource_id=str(payload["candidateId"]),
                    correlation_id=correlation_id,
                    metadata={"reason": "stale"},
                )
            if outcome == MISSING:
                # Wrong tenant or no such candidate: nothing to delete, and retrying cannot change that.
                logger().warning(
                    "deletion job has no candidate",
                    extra={"event_type": DELETION_EVENT, "message_id": str(row["id"]), "organization_id": str(row["organization_id"]), "dead_lettered": True},
                )
                session.execute(
                    text("UPDATE outbox_messages SET dead_lettered_at = now() WHERE id = :id"),
                    {"id": row["id"]},
                )
            else:
                session.execute(
                    text("UPDATE outbox_messages SET published_at = now() WHERE id = :id"),
                    {"id": row["id"]},
                )
            session.commit()
            if outcome == DELETED:
                deleted += 1
        return deleted
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def sweep_retention() -> int:
    """Queue deletion for candidates whose retention window has ended. Legal hold skips the row.

    Only organizations that activated automatic deletion with a period are considered (issue #232); the lookup
    function filters on that, because the deletion it starts is irreversible.
    """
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
            _queue(
                session,
                organization_id=row["organization_id"],
                candidate=candidate,
                correlation_id=str(uuid7()),
                source="retention",
                actor=None,
            )
            session.commit()
            queued += 1
        return queued
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

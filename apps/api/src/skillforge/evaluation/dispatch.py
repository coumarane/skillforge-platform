"""Score submitted attempts from the evaluation outbox. Duplicate delivery is a no-op."""

from __future__ import annotations

import json
from uuid import UUID

from sqlalchemy import text

from skillforge.db import apply_context, session_factory
from skillforge.logs import outbox_failure
from skillforge.services import evaluate_attempt

MAX_ATTEMPTS = 5


def dispatch_evaluations() -> int:
    session = session_factory()()
    scored = 0
    try:
        rows = session.execute(text("SELECT * FROM skillforge_unpublished_evaluations()")).mappings().all()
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
                evaluate_attempt(session, UUID(str(row["organization_id"])), UUID(str(payload["attemptId"])))
            except Exception as error:
                session.rollback()
                apply_context(
                    session,
                    organization_id=str(row["organization_id"]),
                    user_id=None,
                    candidate_id=None,
                    platform_admin=False,
                )
                attempts = int(row["attempts"]) + 1
                outbox_failure(
                    event_type="evaluation.requested",
                    message_id=row["id"],
                    organization_id=row["organization_id"],
                    attempts=attempts,
                    error=error,
                    dead_lettered=attempts >= MAX_ATTEMPTS,
                )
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
            session.execute(
                text("UPDATE outbox_messages SET published_at = now() WHERE id = :id"),
                {"id": row["id"]},
            )
            session.commit()
            scored += 1
        return scored
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

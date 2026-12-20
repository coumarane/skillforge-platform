"""One retry policy for every outbox consumer: bounded attempts, exponential backoff with jitter, dead letter.

A failure is recorded on the row itself (`attempts`, `available_at`, `dead_lettered_at`), so the policy holds
across worker restarts. The lookup functions skip dead-lettered rows and rows whose `available_at` is in the
future, so a failing message neither spins nor starves newer messages.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session

from skillforge.logs import outbox_failure


@dataclass(frozen=True)
class RetryPolicy:
    max_attempts: int
    base_seconds: int = 30
    cap_seconds: int = 3600

    def delay_seconds(self, attempts: int, rng: random.Random | None = None) -> int:
        """Equal jitter: half of the exponential step is fixed, the other half is random.

        The fixed half keeps a minimum spacing between retries; the random half spreads workers that failed
        together, so they do not retry in lockstep.
        """
        step = min(self.base_seconds * 2 ** max(attempts - 1, 0), self.cap_seconds)
        half = step / 2
        return int(half + (rng or random).uniform(0, half))


EVALUATION = RetryPolicy(max_attempts=8)
MAIL = RetryPolicy(max_attempts=8)
DELETION = RetryPolicy(max_attempts=8)


def record_failure(
    session: Session,
    *,
    row: dict[str, Any],
    event_type: str,
    policy: RetryPolicy,
    error: BaseException,
    terminal_payload: dict[str, Any] | None = None,
) -> bool:
    """Count one failed delivery. Returns True when the message is now dead-lettered.

    `terminal_payload`, when given, replaces the payload on dead letter (for example to drop an encrypted
    token that will never be sent). The caller commits.
    """
    attempts = session.execute(
        text("UPDATE outbox_messages SET attempts = attempts + 1 WHERE id = :id RETURNING attempts"),
        {"id": row["id"]},
    ).scalar_one()
    dead = attempts >= policy.max_attempts
    if dead:
        session.execute(
            text(
                """
                UPDATE outbox_messages
                SET dead_lettered_at = now(),
                    payload = COALESCE(CAST(:payload AS jsonb), payload)
                WHERE id = :id
                """
            ),
            {"id": row["id"], "payload": None if terminal_payload is None else _json(terminal_payload)},
        )
    else:
        session.execute(
            text("UPDATE outbox_messages SET available_at = now() + make_interval(secs => :delay) WHERE id = :id"),
            {"id": row["id"], "delay": policy.delay_seconds(int(attempts))},
        )
    outbox_failure(
        event_type=event_type,
        message_id=row["id"],
        organization_id=row["organization_id"],
        attempts=int(attempts),
        error=error,
        dead_lettered=dead,
    )
    return dead


def _json(value: dict[str, Any]) -> str:
    import json

    return json.dumps(value)

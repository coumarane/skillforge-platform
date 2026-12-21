"""Erasure ledger kept outside the application database's backup and restore boundary (issue #248).

Restoring the application database from a backup taken before an erasure brings the candidate's personal data back.
The ledger is a separate database that a restore of the application database does not touch. It records which
candidate was erased in which organization, and when: ids and a time, no personal data.

Invariant: every ledger entry has an erasure marker (`erasure_events`) in the application database. A restored
database that lacks one has resurrected an erased candidate. Until `reconcile()` re-applies those erasures, the API
answers 503 and the worker does nothing (fail closed), so no one reads or mails the resurrected data.

The deletion job records the ledger entry before it commits the erasure. If the ledger cannot be written, the
erasure is rolled back and retried, so an erasure is never committed without its ledger entry.
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, make_url

from skillforge.config import get_settings
from skillforge.db import apply_context, session_factory
from skillforge.ids import uuid7
from skillforge.logs import logger

LEDGER_SCHEMA = """
CREATE TABLE IF NOT EXISTS skillforge_erasure_ledger (
  organization_id uuid NOT NULL,
  subject_id uuid NOT NULL,
  erased_at timestamptz NOT NULL,
  recorded_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (organization_id, subject_id)
)
"""
# While the gate is closed, the check is repeated at most this often.
RECHECK_SECONDS = 15.0

Entry = tuple[str, str]

_engine: Engine | None = None
_gate: dict[str, Any] = {"open": False, "checked_at": None}


class ReconciliationPending(RuntimeError):
    """The application database lacks erasures the ledger records, or the ledger cannot be read."""


def enabled() -> bool:
    return bool(get_settings().erasure_ledger_url)


def ledger_engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = create_engine(get_settings().erasure_ledger_url, pool_pre_ping=True, connect_args={"connect_timeout": 5})
    return _engine


def reset() -> None:
    """Forget the engine and the gate state (configuration changed, or a test switched databases)."""
    global _engine
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _gate.update(open=False, checked_at=None)


def create_local_database() -> None:
    """Local environments only: create the ledger database on the configured server if it does not exist."""
    url = make_url(get_settings().erasure_ledger_url)
    name = url.database or ""
    if not name.replace("_", "").isalnum():
        raise ValueError("unsafe ledger database name")
    engine = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with engine.connect() as connection:
            if connection.execute(text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": name}).first() is None:
                connection.execute(text(f'CREATE DATABASE "{name}"'))
    finally:
        engine.dispose()


def ensure_schema() -> None:
    with ledger_engine().begin() as connection:
        connection.execute(text(LEDGER_SCHEMA))


def record(organization_id: UUID | str, subject_id: UUID | str, erased_at: datetime | None = None) -> None:
    """Write one erasure to the ledger. Raises when the ledger cannot be written; the caller must not commit then."""
    if not enabled():
        return
    ensure_schema()
    with ledger_engine().begin() as connection:
        connection.execute(
            text(
                """
                INSERT INTO skillforge_erasure_ledger (organization_id, subject_id, erased_at)
                VALUES (:organization_id, :subject_id, :erased_at)
                ON CONFLICT (organization_id, subject_id) DO NOTHING
                """
            ),
            {"organization_id": str(organization_id), "subject_id": str(subject_id), "erased_at": erased_at or datetime.now(UTC)},
        )


def ledger_entries() -> dict[Entry, datetime]:
    ensure_schema()
    with ledger_engine().connect() as connection:
        rows = connection.execute(text("SELECT organization_id, subject_id, erased_at FROM skillforge_erasure_ledger")).all()
    return {(str(row.organization_id), str(row.subject_id)): row.erased_at for row in rows}


def application_markers() -> dict[Entry, datetime]:
    session = session_factory()()
    try:
        rows = session.execute(text("SELECT organization_id, subject_id, erased_at FROM skillforge_erasure_markers()")).all()
        session.rollback()
    finally:
        session.close()
    return {(str(row.organization_id), str(row.subject_id)): row.erased_at for row in rows}


def missing() -> dict[Entry, datetime]:
    """Ledger entries whose erasure the application database does not have."""
    markers = application_markers()
    return {entry: erased_at for entry, erased_at in ledger_entries().items() if entry not in markers}


def sync() -> int:
    """Copy erasure markers the ledger does not have yet, such as erasures from before the ledger existed."""
    if not enabled():
        return 0
    known = ledger_entries()
    added = 0
    for (organization_id, subject_id), erased_at in application_markers().items():
        if (organization_id, subject_id) not in known:
            record(organization_id, subject_id, erased_at)
            added += 1
    return added


def gate_open() -> bool:
    """True when the application may serve users: no ledger, or every ledger erasure is present.

    Fails closed: an unreadable ledger or application database keeps the gate shut. Once open, it stays open for
    the life of the process; a restore is done with the application stopped (DISASTER_RECOVERY.md section 4).
    """
    if not enabled() or _gate["open"]:
        return True
    now = time.monotonic()
    if _gate["checked_at"] is not None and now - _gate["checked_at"] < RECHECK_SECONDS:
        return False
    _gate["checked_at"] = now
    try:
        pending = missing()
    except Exception as error:  # noqa: BLE001 - any failure to read either side keeps the gate closed
        logger().error("erasure ledger check failed", extra={"error_type": type(error).__name__})
        return False
    if pending:
        logger().error("erasure reconciliation pending", extra={"count": len(pending)})
        return False
    try:
        added = sync()
    except Exception as error:  # noqa: BLE001 - the check passed; a failed catch-up is retried at the next start
        logger().warning("erasure ledger sync failed", extra={"error_type": type(error).__name__})
    else:
        if added:
            logger().info("erasure ledger synchronized", extra={"count": added})
    _gate["open"] = True
    return True


def require_open() -> None:
    if not gate_open():
        raise ReconciliationPending("erasure reconciliation is pending")


def reconcile() -> dict[str, int]:
    """Re-apply every erasure the ledger records and the application database lacks. Safe to run again.

    A candidate still present is erased again with the deletion job's own procedure; a legal hold restored with the
    backup is cleared, because the ledger shows the erasure happened after that hold was released. A candidate the
    backup predates gets its marker only. Each erasure commits alone; the first failure stops the run and leaves the
    gate closed.
    """
    from skillforge.candidates.deletion import DELETED, perform_deletion
    from skillforge.services import audit

    if not enabled():
        raise ReconciliationPending("SKILLFORGE_ERASURE_LEDGER_URL is not set")
    run_id = str(uuid7())
    counts = {"reapplied": 0, "markersOnly": 0}
    for (organization_id, subject_id), erased_at in sorted(missing().items()):
        session = session_factory()()
        try:
            apply_context(session, organization_id=organization_id, user_id=None, candidate_id=None, platform_admin=False)
            candidate = session.execute(
                text("SELECT status FROM candidates WHERE id = :id AND organization_id = :organization_id FOR UPDATE"),
                {"id": subject_id, "organization_id": organization_id},
            ).first()
            reapplied = candidate is not None and candidate.status != "deleted"
            if reapplied:
                session.execute(
                    text("UPDATE candidates SET status = 'deletion_pending', legal_hold = false, updated_at = now() WHERE id = :id"),
                    {"id": subject_id},
                )
            # The marker first, with the original time, so the deletion procedure does not record a second erasure.
            session.execute(
                text(
                    """
                    INSERT INTO erasure_events (id, organization_id, subject_id, erased_at)
                    VALUES (:id, :organization_id, :subject_id, :erased_at)
                    ON CONFLICT (organization_id, subject_id) DO NOTHING
                    """
                ),
                {"id": uuid7(), "organization_id": organization_id, "subject_id": subject_id, "erased_at": erased_at},
            )
            if reapplied:
                outcome = perform_deletion(session, UUID(organization_id), UUID(subject_id), run_id)
                if outcome != DELETED:
                    raise ReconciliationPending(f"erasure could not be re-applied: {outcome}")
            organization = session.execute(text("SELECT 1 FROM organizations WHERE id = :id"), {"id": organization_id}).first()
            if organization is not None:
                audit(
                    session,
                    organization_id=UUID(organization_id),
                    actor_user_id=None,
                    action="candidate.erasure_reconciled",
                    resource_type="candidate",
                    resource_id=subject_id,
                    correlation_id=run_id,
                    metadata={"erasedAt": erased_at.isoformat(), "reapplied": reapplied},
                )
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()
        counts["reapplied" if reapplied else "markersOnly"] += 1
    _gate.update(open=False, checked_at=None)
    if missing():
        raise ReconciliationPending("erasures are still missing after reconciliation")
    return counts

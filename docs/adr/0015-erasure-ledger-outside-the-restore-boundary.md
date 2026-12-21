# ADR 0015: Erasure ledger outside the restore boundary

- Status: Accepted
- Date: 2026-12-21
- Deciders: owner instruction of 2026-12-21 ("Phase 1 Final Hardening"), issue #248

## Context

Candidate deletion erases rows in the application database. A restore from a backup taken before the erasure brings the personal data back, and nothing in the restored database records that the erasure happened: its `erasure_events` marker was written after the backup too. The owner required that a restore never make erased candidate data accessible again, that the reconciliation information live outside the restore boundary, that reconciliation run before users return, and that the system fail closed if it cannot.

## Decision

Keep an erasure ledger in a separate PostgreSQL database, configured with `SKILLFORGE_ERASURE_LEDGER_URL`. A restore of the application database does not touch it. The operator places it outside the application database's backup and point-in-time-recovery regime, and backs it up on its own.

- The ledger holds `(organization_id, subject_id, erased_at, recorded_at)`. No name, email or other personal data.
- The deletion job writes the ledger entry before it commits the erasure. If the ledger cannot be written, the erasure rolls back and the job retries, so no committed erasure lacks a ledger entry.
- Invariant: every ledger entry has an `erasure_events` marker in the application database. The API and the worker check it before serving. While an entry is missing, or either database cannot be read, every API route except `/health` answers 503 `erasure-reconciliation-pending` and every worker task does nothing.
- `python -m skillforge.cli erasures reconcile` re-applies each missing erasure with the deletion job's own procedure, records the marker with the original time, and audits `candidate.erasure_reconciled`. A legal hold restored with the backup is cleared, because the ledger proves the erasure happened after that hold was released. A failure stops the run and the gate stays closed.
- On first start with a ledger, existing markers are copied into it.
- The ledger table is created by the application (`CREATE TABLE IF NOT EXISTS`), not by Alembic: it is not part of the application schema and does not share its migration history.
- Production refuses to start without a ledger, and every environment refuses a ledger URL naming the application database.

## Consequences

- A ledger outage stops deletions (they retry with backoff) and keeps a restarting API closed. Erasure durability is chosen over availability.
- The application never reopens on a restored database that predates an erasure without that erasure being applied again.
- The ledger must not be restored together with the application database to the same earlier time. If the ledger itself is ever restored, erasures recorded after its backup are lost from it; its backup regime must therefore be at least as recent as the application database's, and it is restored only when it is lost.
- If the application commit fails after the ledger write, the ledger lists a candidate who is still pending deletion. The deletion job retries and erases it. A legal hold placed in that window would be overridden by a later reconciliation; that window is a failed commit followed by a hold, and is accepted.

## Alternatives considered

- Keep `erasure_events` alone and re-apply after restore. Rejected: the markers are inside the restore boundary, so a restore removes the very markers it needs.
- Object storage for the ledger. Rejected for now: the restore procedure rolls object storage back to the restore time, and the ledger must not roll back.
- Backup retention shorter than the deletion SLA. Kept as an operator option in DISASTER_RECOVERY.md, not as the control.

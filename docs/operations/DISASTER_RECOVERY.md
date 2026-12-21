# Disaster recovery

| | |
| --- | --- |
| Status | Phase 1 local Compose drill completed. See [the 2026-12-19 drill log](BACKUP_RESTORE_DRILL_2026-12-19.md). Erasure reconciliation after restore implemented and tested on disposable PostgreSQL (issue #248). Production backup and restore remain undemonstrated. |
| Version | 0.1.0 |
| Date | 2026-12-17 |

These targets are what a production operator should configure before real candidate data. Phase 1's local drill (backlog E11-04) proves the procedure on Compose volumes. It does not prove the production RPO.

## 1. What has to be recoverable

| Store | Contents | Loss impact |
| --- | --- | --- |
| Application PostgreSQL | Tenants, attempts, scores, audit, sessions, outbox | Cannot grade or explain results |
| Object storage | Assets, submissions files, evidence, recordings | Attempts exist but files are missing |
| Keycloak PostgreSQL | Staff identities and sessions in the IdP | Staff cannot log in. Candidate invitation sessions live in the application database. |
| Erasure ledger PostgreSQL | Which candidates were erased, in which organization, when. Ids and times only | A restore of the application database could bring back erased candidates. The application refuses to serve until it can read the ledger. |
| Broker | Queues, rate limits, realtime fan-out | Transient. Not a system of record. |
| Images and Helm values | Ability to redeploy | Operational, not candidate data |
| Terraform state | Ability to change infrastructure | Operational |

The broker is rebuildable. Do not put the only copy of a submission there.

## 2. Targets

Proposed production targets, to be accepted by the owner before go-live:

| Target | Value | Meaning |
| --- | --- | --- |
| RPO | 15 minutes | Point-in-time recovery on PostgreSQL. Object storage replication or versioning within the same window. |
| RTO | 4 hours | Control plane can accept reads and new attempts. In-flight workspace VMs are not restored; they are failed and the candidate may resume the attempt if the deadline still allows, from saved drafts. |
| Backup retention | Not longer than the privacy retention the operator promises, unless the backup system can exclude deleted subjects | Avoid keeping erased candidates in backups longer than promised. Restores re-apply erasures through the erasure ledger (section 5). |

Local and CI environments have no RPO commitment.

A workspace that dies is failed, not restored from a disk snapshot, in the Phase 2 design. Restoring a candidate VM from a snapshot is a forensic path, not the availability path, and it needs the same access controls as the live VM.

## 3. Backup design

PostgreSQL:

- Continuous archiving (WAL) plus a daily base backup, or a managed service equivalent.
- Backups encrypted with a key the application does not hold.
- Backup location is not the same failure domain as the primary disk.
- The migration role and the application role are not the backup role.

Object storage:

- Versioning on the confidential bucket.
- Replication to a second location if the operator's RPO requires it.
- Lifecycle rules that do not delete confidential objects younger than the attempt they belong to. The application deletion job is the authority for erasing a candidate. Bucket lifecycle is a backstop for orphan uploads, not the erasure mechanism.

Keycloak:

- Its database is in the same backup regime and a separate restore test, because restoring the application without the IdP does not bring staff back.

Audit:

- WAL captures audit inserts. A restore returns them. The hash chain is validated after restore.

Erasure ledger ([ADR 0015](../adr/0015-erasure-ledger-outside-the-restore-boundary.md)):

- A separate database, `SKILLFORGE_ERASURE_LEDGER_URL`, outside the application database's backup and point-in-time-recovery regime. A restore of the application database never touches it.
- Backed up on its own, at least as often as the application database. It is restored only if it is itself lost, never rolled back together with the application database.
- Production refuses to start without it.

## 4. Restore procedure

1. Declare the incident and stop writes. Scale API and worker to zero so they do not emit new outbox rows into a half-restored database.
2. Restore PostgreSQL to the chosen time. Note the time in the incident record.
3. Restore object storage to the same time, or accept versioned objects and delete versions newer than that time.
4. Re-apply erasures: `python -m skillforge.cli erasures reconcile` against the restored database, with the production ledger configured. It prints counts only and exits non-zero on failure. `python -m skillforge.cli erasures check` must then report `"pending": 0`. Until it does, the API answers 503 `erasure-reconciliation-pending` on every route except `/health`, and the worker does nothing, so a forgotten step cannot reopen erased data. If the ledger cannot be read, the application stays closed: restore the ledger's own connectivity first.
5. Run the audit hash verifier.
6. Run a read-only check: one known attempt's snapshot digest matches, one candidate export still excludes the other tenant.
7. Start a single API replica. Confirm `/ready` (it is 503 while reconciliation is pending).
8. Start workers. Confirm the outbox drains or that messages from the lost window are understood. Mail queued for an erased candidate in the restored outbox was cancelled by step 4.
9. Start the remaining replicas.
10. Tell affected organizations whether any attempts in the RPO window need to be re-saved. Drafts not yet committed are gone. That is the RPO.

A restore into a new cluster is preferred over writing over a database that might still be the primary. Do not run two primaries.

## 5. Deletion versus backup

Erasure requests are not finished if a backup from yesterday still contains the email and will be restored next month onto production.

**Implemented (issue #248, [ADR 0015](../adr/0015-erasure-ledger-outside-the-restore-boundary.md)):** every erasure is recorded in the erasure ledger before it commits, and re-applied after any restore before the instance is opened.

- The ledger holds `(organization_id, subject_id, erased_at, recorded_at)`: candidate and organization ids and times, no email, no name. `erasure_events` in the application database holds the same markers; it is the exception to "delete everything about the person" and is restored with the database.
- After a restore, any ledger entry without a marker means the restored database predates that erasure. The API and the worker refuse to run (fail closed) until `erasures reconcile` re-applies it with the deletion job's own procedure. A legal hold restored with the backup is cleared, because the ledger proves the erasure came after that hold.
- If the ledger cannot be written, the deletion rolls back and retries.
- Reproducible test: `apps/api/tests/integration/test_erasure_reconciliation.py` creates a synthetic candidate, takes a `pg_dump` backup, erases the candidate, restores the backup with `pg_restore` into a new database, shows the API answering 503 and the worker sending nothing, runs reconciliation, and verifies that no table mentions the candidate's email.

Operators may still keep backup retention inside the deletion SLA as an additional measure.

## 6. Drills

| Drill | When | Record |
| --- | --- | --- |
| Restore local Compose database and read an attempt | Phase 1, backlog E11-04 | [Drill log](BACKUP_RESTORE_DRILL_2026-12-19.md) |
| Restore with erasure reconciliation, against disposable PostgreSQL | Every CI run (`test_erasure_reconciliation.py`) | Test result |
| Restore staging from backup and re-apply erasure markers | Before production data | Date, duration, person |
| Lose one API replica | Staging, after HA exists | Confirm no user-visible error beyond a single retry |
| Lose the broker | Staging | Confirms submits still commit and evaluations catch up |

A drill that has not been done is not a control. The local Compose drill recorded in [BACKUP_RESTORE_DRILL_2026-12-19.md](BACKUP_RESTORE_DRILL_2026-12-19.md) restored one attempt row into a separate database. It does not claim a production RPO. Staging and production drills remain undone.

## 7. Incident communication

The operator owns candidate notification duties. The product's contribution is an accurate audit trail and a restore that does not mix tenants. There is no in-product status page in Phase 1.

Security incidents follow `SECURITY.md` plus the operator's breach process. A sandbox escape is a containment incident: set `execution_enabled` false, destroy running workspaces, then investigate.

## 8. Dependencies and single points of failure

| Component | Phase 1 expectation |
| --- | --- |
| PostgreSQL | One primary. HA is an operator choice before production. |
| Broker | Single instance is acceptable locally. Production should have the broker's own persistence or accept queue replay from the outbox. The outbox makes broker loss survivable for work, not for in-memory rate-limit counters. |
| Object storage | Durable bucket. MinIO in Compose is a single disk and is not production. |
| Keycloak | Restore-tested separately. |
| Execution nodes | Disposable. Loss fails the workspace. |

## 9. Open choices

- Managed PostgreSQL versus operator-run, decided when a cloud is approved.
- Backup product, decided by the operator.
- Whether 15-minute RPO is worth the WAL cost for the first production. It is the proposed default because candidate drafts are painful to lose.

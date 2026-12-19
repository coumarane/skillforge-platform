# Disaster recovery

| | |
| --- | --- |
| Status | Phase 1 local Compose drill completed. See [the 2026-12-19 drill log](BACKUP_RESTORE_DRILL_2026-12-19.md). Production backup and restore remain undemonstrated. |
| Version | 0.1.0 |
| Date | 2026-12-17 |

These targets are what a production operator should configure before real candidate data. Phase 1's local drill (backlog E11-04) proves the procedure on Compose volumes. It does not prove the production RPO.

## 1. What has to be recoverable

| Store | Contents | Loss impact |
| --- | --- | --- |
| Application PostgreSQL | Tenants, attempts, scores, audit, sessions, outbox | Cannot grade or explain results |
| Object storage | Assets, submissions files, evidence, recordings | Attempts exist but files are missing |
| Keycloak PostgreSQL | Staff identities and sessions in the IdP | Staff cannot log in. Candidate invitation sessions live in the application database. |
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
| Backup retention | Not longer than the privacy retention the operator promises, unless the backup system can exclude deleted subjects | Avoid resurrecting erased candidates |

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

## 4. Restore procedure

1. Declare the incident and stop writes. Scale API and worker to zero so they do not emit new outbox rows into a half-restored database.
2. Restore PostgreSQL to the chosen time. Note the time in the incident record.
3. Restore object storage to the same time, or accept versioned objects and delete versions newer than that time.
4. Run the audit hash verifier.
5. Run a read-only check: one known attempt's snapshot digest matches, one candidate export still excludes the other tenant.
6. Start a single API replica. Confirm `/ready`.
7. Start workers. Confirm the outbox drains or that messages from the lost window are understood.
8. Start the remaining replicas.
9. Tell affected organizations whether any attempts in the RPO window need to be re-saved. Drafts not yet committed are gone. That is the RPO.

A restore into a new cluster is preferred over writing over a database that might still be the primary. Do not run two primaries.

## 5. Deletion versus backup

Erasure requests are not finished if a backup from yesterday still contains the email and will be restored next month onto production. The operator either:

- Keeps backup retention inside the deletion SLA in a way counsel accepts, or
- Tracks erasure ids and re-applies them after any restore before the instance is opened.

**Proposed default:** re-apply a stored list of deletion ids as a mandatory restore step. The list itself contains candidate ids and organization ids, not emails. Phase 1's deletion job should append those ids to `erasure_events(id, organization_id, subject_id, erased_at)`. This table is the exception to "delete everything about the person": it is the marker that stops a restore from undoing the erasure. It has no email and no name.

Add `erasure_events` to the first schema. It is small and it prevents a known privacy failure.

## 6. Drills

| Drill | When | Record |
| --- | --- | --- |
| Restore local Compose database and read an attempt | Phase 1, backlog E11-04 | [Drill log](BACKUP_RESTORE_DRILL_2026-12-19.md) |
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

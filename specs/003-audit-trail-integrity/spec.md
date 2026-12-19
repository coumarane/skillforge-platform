# Spec: audit trail integrity and read API

- Spec id: `specs/003-audit-trail-integrity`
- Issues: #51 (E9-01, US-004); used by #60 (audit screens), #12 (platform audit)
- Phase: 1
- Backlog id: E9-01
- Requirements: FR-IAM-007, FR-AUD-001, FR-IAM-027
- Status of this document: approved 2026-12-19. Task status lives on the GitHub issues.

## Outcome

An Auditor lists their organization's audit events with filters and pagination, and can check that the trail has not been altered. Every audit row is append-only and covered by a hash chain that includes all of its fields.

## Findings in the current implementation

`services.audit` already writes `prev_hash` and `event_hash`, and the application role cannot `UPDATE` or `DELETE` audit rows. Two gaps remain:

1. **The hash omits fields.** It covers the previous hash, action, resource type and id, and metadata. It does not cover `id`, `organization_id`, `actor_user_id`, `correlation_id` or `occurred_at`, so those could be altered without breaking the chain.
2. **The chain can fork.** The previous hash is read with `ORDER BY occurred_at DESC LIMIT 1` and no lock. Two concurrent transactions read the same predecessor, and `occurred_at` (the transaction start time) does not give a total order.

## Decisions

1. **One chain per organization**, plus one platform chain for `organization_id IS NULL`. Each row gets `seq bigint`, unique per chain, gap-free.
2. **The chain head is locked.** A new table `audit_chain_heads(chain_key uuid PRIMARY KEY, seq bigint, event_hash text)` uses the organization id, or the all-zero UUID for the platform chain. `audit()` runs `SELECT … FOR UPDATE` on the head, writes the row with `seq + 1`, and updates the head in the same transaction. Concurrent writers serialize per organization only.
3. **Hash version 2** covers the canonical JSON (sorted keys, no whitespace, UTF-8) of `{v, seq, prev, id, organization_id, actor_user_id, action, resource_type, resource_id, correlation_id, occurred_at, metadata}`. `occurred_at` is set by the application with microsecond precision before hashing. `hash_version smallint` is stored on each row. Existing rows keep version 1 and stay verifiable under the version 1 rule; the migration assigns their `seq` in `(occurred_at, id)` order. A verification that meets a version 1 segment reports it as `legacy` rather than failing.
4. **Metadata is allowlisted per action.** `audit/actions.py` registers every action with its resource type and the metadata keys it may carry (scalars or short lists of scalars). `audit()` refuses an unregistered action or key. This is how submission bodies, answer keys and tokens stay out of the trail: they have no registered key.
5. **A trigger also refuses UPDATE and DELETE** on `audit_events` and `audit_chain_heads` (except the head update inside `audit()`, done through a `SECURITY DEFINER` function). This adds a second layer beyond the grant revocation.
6. **Verification** walks one chain in `seq` order, recomputes each hash, and checks `prev` links and seq continuity. It returns `{ verified, checked, legacy, firstFailure: { seq, reason } | null }`. It is offered two ways:
   - as an operator CLI, `skillforge audit verify --organization <id|platform>`;
   - as `POST /audit-events:verify` for an Auditor's own organization, bounded to 100,000 rows per call with a `fromSeq` cursor.

## Acceptance criteria

- `GET /audit-events` (`org.audit.read`):
  - Returns the active organization's events, newest first, with cursor pagination (`limit` ≤ 100).
  - Filters: `action`, `resourceType`, `actorUserId`, `from`, `to`.
  - DTO: `id, seq, occurredAt, actor { userId, displayName }, action, resourceType, resourceId, correlationId, metadata`.
  - Another organization's events never appear (RLS and test).
- `POST /audit-events:verify` returns `verified: true` on an untouched chain. After a test alters any single field of a row through the migration role, it reports that row's `seq` as the first failure.
- Twenty concurrent `audit()` calls in one organization produce `seq` 1..20 with no fork (integration test with parallel sessions).
- An unregistered action or metadata key raises before anything is written; every action used in the code is registered (a test walks the call sites or the registry is imported by every caller).
- `UPDATE` and `DELETE` on `audit_events` fail for the application role, and also through the trigger.
- Existing version 1 rows verify as `legacy`, and the first version 2 row links to the last version 1 hash.
- No audit row contains a token, a password, a submission body or an answer key: the allowlist test plus a scan of the integration-test audit rows for sentinel values.

## API contract

| Method | Path | Permission | Notes |
| --- | --- | --- | --- |
| GET | `/audit-events` | `org.audit.read` | filters and pagination per §1 |
| POST | `/audit-events:verify` | `org.audit.read` | body `{ fromSeq? }`; 200 result as in decision 6 |

Platform-chain reading and verification use `platform.audit.read` and come with #12.

## Data model

One migration in #51:
- `audit_events`: add `seq bigint`, `hash_version smallint NOT NULL DEFAULT 1`, unique `(organization_id, seq)` with `NULLS NOT DISTINCT`, and a backfill of `seq`.
- New table `audit_chain_heads`.
- Function `skillforge_append_audit(...)` (`SECURITY DEFINER`, fixed `search_path`) performs the head lock, the insert and the head update.
- Triggers refuse UPDATE and DELETE.
- The index `audit_events(organization_id, seq DESC)` serves the list.

## Out of scope

Audit screens (#60), platform audit reading (#12), export of audit data, and external anchoring of chain heads (for example periodic publication of the head hash). External anchoring is noted as a later hardening option.

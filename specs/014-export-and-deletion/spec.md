# Spec: candidate export and deletion

- Spec id: `specs/014-export-and-deletion`
- Issues: #52 (E9-02), #53 (E9-03)
- Phase: 1
- Requirements: FR-CAND-008, FR-CAND-009, FR-PRIV-003 to FR-PRIV-005; PD-05
- Status of this document: approved 2026-12-19 against the owner direction for asynchronous idempotent deletion, existing retention defaults, privacy safeguards, and audit without unnecessary personal data. This is not a legal opinion and does not invent retention law. Finalized 2026-12-20 by Claude Code during the #53 review: the erasure scope, legal hold after request, retry backoff, and the retention start are stated below. Task status lives on the GitHub issues.
- ADRs: 0004, 0006, 0011

## Outcome

An authorized user, or the candidate for their own data, exports a documented JSON document. Deletion is asynchronous, idempotent, skipped under legal hold, and audited without name or email.

## Functional requirements

- Export JSON contains profile, submissions, and published scores for that candidate only.
- Export is audited.
- Deletion replaces email and display name with NULL; clears drafts and submission payloads; clears manual review comments, follow-up notes and published report comments; erases the recipient from mail notifications and mail outbox rows, cancelling unsent mail; removes stored idempotent responses that name the candidate or the assignment; revokes sessions and unused invitations; sets status `deleted`; and inserts `erasure_events`. Scores stay, attached to the anonymous candidate. Phase 1 candidates upload no objects, so there is nothing to delete from object storage.
- A legal hold placed after the request wins: the job closes, the previous status is restored, and `candidate.deletion_skipped` is audited.
- A failing job retries with exponential backoff (30 s to 1 h) and is dead-lettered after 8 attempts. A repeated request for a candidate whose job was dead-lettered queues a fresh job (`source: retry`).
- The retention sweep runs only when the operator sets `SKILLFORGE_RETENTION_SWEEP=true` (owner decision on the 180-day default is open).
- The request and each retention queueing are audited as `candidate.deletion_requested` with `source`, never name or email.
- A second run is a no-op.
- Legal hold skips the candidate.
- Retention uses the organization `retention_days` default 180 after event close, plus the existing operational window default of 30 days after a deletion request (FR-PRIV-004). A candidate never assigned to an event has no retention start and is not swept.

## Technical design

`POST /candidates/{id}:export` returns 200 JSON for a small record or 202 with a job id if the export is large. Phase 1 may return 200 when the payload is the documented small graph.

`POST /candidates/{id}:delete` sets `deletion_pending` and writes an outbox row. The worker performs the deletion in tenant context. `#53` also runs the retention sweep.

## API contract

Existing export and delete routes. Delete returns 202 `{ jobId, status: "deletion_pending" }`. Export of another candidate without permission is 404.

## Data model

Existing candidate columns, `erasure_events`, outbox. Application role cannot update or delete `erasure_events`.

## Security and tenant isolation

Two-organization test: deletion of A does not change B. Export never includes another candidate. Audit metadata has candidate id only.

## Error handling

409 legal hold. 404 foreign id. Second delete of an already deleted candidate returns the deleted status.

## Acceptance criteria

- Export JSON is limited to that candidate.
- Action is audited.
- Second deletion run is a no-op.
- Legal hold skips the candidate.
- Email search no longer finds a deleted candidate.
- Audit event has no email.
- After deletion, no table holds the candidate's email or name (checked by scanning every table).
- An unused invitation of a deleted or pending candidate cannot be redeemed.

## Automated testing

Integration tests for export scope, deletion idempotency, legal hold, neighbor isolation, and audit redaction.

## Dependencies

#37 and #47 for #52. #16 and #52 for #53.

## Operational considerations

`#53` is irreversible data deletion. Its implementation pull request stays unmerged until independent review. Do not run deletion against ordinary development data.

## Out of scope

Organization-wide silent cascade, production backup replay drills beyond the existing local drill.

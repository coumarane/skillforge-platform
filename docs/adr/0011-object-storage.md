# ADR 0011: Object storage

- Status: Accepted
- Date: 2026-12-17
- Deciders: Phase 0 architecture baseline

## Context

Challenge assets, submission files, evaluation logs, and later recordings do not belong in PostgreSQL. They can be large, they have a different backup rhythm, and confidential objects need a different access policy from public starter files.

Local development must work without a cloud account.

## Decision

Use the S3 API.

- Local and default self-hosted: MinIO, version-pinned.
- Two buckets: `skillforge-assets` and `skillforge-confidential`.
- The application generates object keys. Clients never submit a raw key.
- Phase 1 downloads are authorized by the API and streamed. Browsers do not receive storage credentials.
- Confidential kinds cannot be stored as public. The database check and the bucket split both apply.
- Server-side encryption is required in any shared or production environment.
- Unreferenced uploads are swept. Deletes of candidate data go through the application deletion job, which deletes the object after the database commit via the outbox.

PostgreSQL keeps digests and metadata so an attempt snapshot can detect a changed or missing file.

## Consequences

- Operators who already have S3, Garage, Ceph RGW, or another compatible store can point the endpoint there without an application change.
- MinIO in Compose is a single disk. It is not the production durability story. Production backup is in the disaster-recovery design.
- Presigned URLs are a later optimization with a lifetime under five minutes, not the Phase 1 default.

## Alternatives considered

- Store files in the database. Rejected for large artifacts and for the desire to separate confidential IAM.
- A single bucket with prefixes only. Allowed as a local fallback, not the production recommendation, because a prefix mistake is easier than a wrong bucket policy and we still want the second policy.
- Cloud-only storage. Rejected. It would block self-hosted installs and would spend money before approval.

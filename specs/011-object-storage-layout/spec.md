# Spec: public and confidential object storage

- Spec id: `specs/011-object-storage-layout`
- Issues: #24 (E4-06)
- Phase: 1
- Requirements: FR-CHAL-010, FR-CHAL-011; ADR 0011
- Status of this document: approved 2026-12-19. Task status lives on the GitHub issues.
- ADRs: 0011

## Outcome

Public starter files and confidential solutions or hidden tests live in separate buckets. The Phase 1 API never returns confidential keys to candidates.

## Functional requirements

- Buckets: `skillforge-assets` and `skillforge-confidential`.
- The application generates object keys. Clients never submit a raw key.
- Phase 1 downloads are authorized by the API and streamed.
- Confidential kinds cannot be stored as public.

## Technical design

Upload chooses the bucket from asset kind. Download checks permission, then streams. Candidate attempt views never include confidential asset ids. Presigned URLs stay a later optimization (ADR 0011).

Local fallback of one bucket with prefixes is allowed only when the second bucket cannot be created; production recommendation remains two buckets.

## API contract

`POST /challenge-versions/{id}/assets` and `GET /assets/{id}` as in the API design. Candidate credentials, when introduced, cannot `GetObject` the confidential bucket.

## Data model

Asset metadata stays in PostgreSQL: digest, kind, bucket, generated key. No client-supplied key column.

## Security and tenant isolation

Keys include organization id. Cross-tenant asset ids return 404. Size and type limits apply. No archive extraction on the API.

## Error handling

413 or 422 for size/type. 404 for foreign or confidential assets the caller cannot read.

## Acceptance criteria

- Confidential upload lands in the confidential bucket.
- Candidate responses omit confidential keys.
- A candidate cannot download a confidential asset.
- Cross-tenant download is 404.

## Automated testing

Integration tests against disposable MinIO. Authorization cases for candidate, author, and other tenant.

## Dependencies

#20.

## Operational considerations

Local MinIO remains the pinned digest already used by development stacks. No cloud bucket is provisioned.

## Out of scope

Workspace mounts, malware scanning services, presigned browser uploads.

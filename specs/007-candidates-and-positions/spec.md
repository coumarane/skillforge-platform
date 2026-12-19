# Spec: candidate profiles and job positions

- Spec id: `specs/007-candidates-and-positions`
- Issues: #28 (E5-01), #31 (E5-04); used by #29, #30
- Phase: 1
- Backlog ids: E5-01, E5-04
- Requirements: FR-CAND-001 to FR-CAND-004
- Status of this document: approved 2026-12-19. Task status lives on the GitHub issues.
- ADRs: 0004, 0005

## Outcome

Recruiters create organization-scoped candidate profiles and job positions. A second organization cannot see them. Status transitions follow a closed set.

## Functional requirements

- Profile fields: email, display name, optional position, status.
- Positions belong to one organization.
- Statuses: `invited`, `active`, `withdrawn`, `archived`, `deletion_pending`, `deleted`.
- Invitations attach to a profile; they do not create a staff membership.

## Technical design

New `candidates` package per S1. Unique `(organization_id, email)` where status is not `deleted`. `#28` implements create, read, update and positions. `#31` implements transitions:

- `invited → active | withdrawn`
- `active → withdrawn | archived`
- `withdrawn → archived`
- `archived → deletion_pending` only through #53
- illegal transitions return 409

A withdrawn candidate cannot start a new attempt.

## API contract

Existing design routes: `GET, POST /candidates`, `GET, PATCH /candidates/{id}`, `GET, POST /positions`. `#31` adds `POST /candidates/{id}:withdraw` and `POST /candidates/{id}:archive`.

Candidate DTO for staff includes email. Candidate sessions do not list other profiles.

## Data model

Tables `job_positions` and `candidates` already exist. Add any missing unique index in the `#28` migration. Forced RLS on both tables.

## Security and tenant isolation

RLS test: organization B cannot read organization A's candidate by id (404 / zero rows). Email is personal data and stays out of logs.

## Error handling

422 invalid email or status. 409 illegal transition or duplicate email. 404 cross-tenant.

## Acceptance criteria

- Profile is invisible to a second organization in the RLS test.
- Duplicate email in the same organization is 409.
- Illegal status transition is 409.
- A withdrawn candidate cannot start a new attempt.

## Automated testing

Integration tests for CRUD, RLS, uniqueness, and transitions.

## Dependencies

#10 done. #29 and #31 depend on #28.

## Operational considerations

Purpose-of-processing text is recorded at invitation time (#29), not on profile create.

## Out of scope

Invitation mail (#29), batch invite (#30), export and deletion (#52, #53).

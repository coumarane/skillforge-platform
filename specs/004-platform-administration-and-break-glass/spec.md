# Spec: platform administration and break-glass

- Spec id: `specs/004-platform-administration-and-break-glass`
- Issues: #12 (E2-06, US-003)
- Phase: 1
- Backlog id: E2-06
- Requirements: FR-IAM-009, FR-ADM-001, FR-AUD-001; threat T-20
- Status of this document: approved 2026-12-19 against the owner direction for dedicated platform administration, MFA, least privilege, audited emergency access, and separation from tenant administration. Finalized 2026-12-20 by Claude Code during the #12 review: SkillForge itself enforces MFA from the ID token `amr` claim, grants cannot be extended, and organization suspend is the #17 implementation. Task status lives on the GitHub issues.
- ADRs: 0004, 0005, 0014

## Outcome

A Platform Administrator creates and suspends organizations and reads the platform audit chain. They cannot read a candidate submission, solution, or hidden test until they open a time-bounded break-glass grant with a recorded reason. The grant is audited before any elevated read.

## Functional requirements

- Platform power lives in `platform_administrators`, not in an organization role.
- A platform administrator may sign in with no organization membership.
- Organization Administrators cannot grant platform administration.
- Break-glass requires a reason and lasts at most 60 minutes.
- Submission reads without an active grant are denied and audited.

## Technical design

1. Sign-in resolves `(issuer, subject)` as today. If the user is in `platform_administrators`, the session receives `platform.organizations.manage` and `platform.audit.read` and no organization permission.
2. MFA is performed by the identity provider and enforced by SkillForge. SkillForge does not add a password or TOTP store (ADR 0005). At sign-in it records `sessions.mfa` when the ID token's `amr` claim (RFC 8176) names a value in `PLATFORM_ADMIN_MFA_AMR` (default `otp,hwk,swk,mfa`). Platform permissions require `sessions.mfa`. A platform administrator without a membership and without MFA is refused (`mfa_required`, audited as `auth.mfa_required`). One with a membership gets a staff session without platform permissions. The production identity provider must emit `amr`; Keycloak does so through the AMR mapper and authentication references on the browser flow, as the local realm shows.
3. `POST /organizations` and `POST /organizations/{id}:suspend` require `platform.organizations.manage`. Suspend reuses `identity.revoke_sessions` from S2 with `user_id=None`.
4. `POST /break-glass` writes `break_glass_grants` and the audit row in one transaction, then returns the grant. Later reads of candidate content require an unexpired grant for that organization and set `app.break_glass=on` only for that organization.
5. Ordinary platform administration uses the organizations-table policy only. It does not set a global RLS bypass.

## API contract

| Method | Path | Permission | Success | Errors |
| --- | --- | --- | --- | --- |
| POST | `/organizations` | `platform.organizations.manage` | 201 organization | 422 |
| GET | `/organizations` | `platform.organizations.manage` | 200 page | — |
| POST | `/organizations/{id}:suspend` | `platform.organizations.manage` | 200 organization | 404 |
| POST | `/break-glass` | platform administrator | 201 `{ id, organizationId, expiresAt }` | 422 reason missing or duration > 60 |
| GET | `/break-glass` | `platform.organizations.manage` | 200 recent grants; `?active=true` for active only | — |
| POST | `/break-glass/{id}:revoke` | `platform.organizations.manage` | 200 grant (idempotent) | 404 |
| GET | `/platform/audit-events` | `platform.audit.read` | 200 page of the platform chain | — |

`POST /break-glass` body: `{ organizationId, reason, durationMinutes }`. Reason length 8–500.

A staff or platform session that reads a submission without a grant receives 403 and writes `authz.break_glass_required`. Cross-tenant ids stay 404.

## Data model

One migration:

- `break_glass_grants(id, user_id, organization_id, reason, expires_at, revoked_at, created_at)`.
- RLS: the grant owner and platform administrators may read; inserts go through the service.
- Checks: reason 8–500 characters; `expires_at` after `created_at` and at most 60 minutes later. The application role may update only `revoked_at`, and a trigger lets it change only from null to a value. Grant, elevated read and revocation are audited in the platform chain and in the organization's chain.
- `sessions.mfa boolean NOT NULL DEFAULT false`.
- No grant row stores submission bodies.

## Security and tenant isolation

- Least privilege: platform permissions never imply `attempts.take`, `challenges.solutions.read`, or candidate reads.
- MFA at the IdP; session hashing and CSRF stay as ADR 0005.
- Break-glass is organization-scoped and time-bounded.
- Audit metadata stores the reason and grant id, never submission content.

## Error handling

422 validation, 401 unauthenticated, 403 missing grant, 404 unknown organization. Problem types follow S1.

## Acceptance criteria

- A platform administrator with no membership can sign in and create an organization.
- Creating an organization does not grant candidate-content access.
- Submission read without break-glass is denied and audited.
- Break-glass without a reason is 422. A grant expires at `durationMinutes` and never exceeds 60.
- The audit row for the grant commits before any elevated read succeeds.
- An Organization Administrator cannot insert `platform_administrators`.
- A platform administrator whose ID token has no MFA `amr` value receives no platform permission; without a membership the sign-in fails with `mfa_required`.
- A grant for one organization does not open another organization's submissions.
- The database refuses to extend a grant or to store one longer than 60 minutes.

## Automated testing

Integration tests for sign-in without membership, organization create/suspend, denied submission read, grant expiry, and cross-tenant 404. Authorization matrix covers the new routes.

## Dependencies

#10 done. S2 session revocation is reused by organization suspend (#17), not by this issue's create path.

## Operational considerations

Seed one local platform administrator. Document that production IdP MFA is required. `#12` introduces a privileged access mechanism, so its implementation pull request stays unmerged until independent review.

## Out of scope

Tenant member administration (#14), organization settings (#16), audit screens (#60).

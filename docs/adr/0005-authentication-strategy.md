# ADR 0005: Authentication strategy

- Status: Accepted
- Date: 2026-12-17
- Deciders: Phase 0 architecture baseline

## Context

Staff need enterprise SSO. Candidates are often external and should not receive an organization account. The browser must not hold access tokens where script can read them. Sessions must be revocable when a member is suspended.

## Decision

Staff authentication is OpenID Connect authorization code flow with PKCE.

- Phase 1 issuer: Keycloak, in its own database.
- Later enterprise issuer: Microsoft Entra ID through the same adapter. No second session implementation.
- The application stores a server-side session in PostgreSQL. The cookie contains an opaque id. The table stores a hash.
- Cookie flags: `HttpOnly`, `Secure` outside local HTTP, `SameSite=Lax`.
- Mutations require `X-CSRF-Token`.
- Logout and membership suspension revoke the session row.

External candidates redeem a single-use invitation token. The token is hashed at rest, expiring, and never logged. Redemption creates a scoped session whose user issuer is `urn:skillforge:invitation`. That session can only act as that candidate.

There is no local password database in SkillForge.

## Consequences

- Keycloak is an operational dependency for staff login.
- Invitation sessions do not appear in the corporate IdP, which is what we want for external candidates.
- Session revocation is a database update, immediately effective.
- Entra ID work in Phase 4 is configuration and a test, not a redesign.

## Alternatives considered

- Auth.js storing tokens in a JWT cookie. Rejected. Revocation is weaker, and token contents tend to leak into logs.
- Redis-only sessions. Rejected. Session revocation should survive a broker flush and participate in backups.
- Requiring every candidate to have an IdP account. Rejected for external hiring. Internal candidates may still use OIDC if the organization invites them as members with the Candidate role; the invitation path remains for people who should not be directory users.

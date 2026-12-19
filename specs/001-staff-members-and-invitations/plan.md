# Plan: staff members and invitations

- Spec: `specs/001-staff-members-and-invitations/spec.md`
- Issue: #14

## Approach

A new `organizations` package (`skillforge/organizations/`: `api.py`, `schemas.py`, `service.py`) per the S1 layout; the existing `organizations.py` moves into it. Invitation acceptance extends `identity.begin_login` / `complete_login` with an optional invitation: `POST /auth/login:invitation` validates the token through the lookup function and stores the invitation id on the login request; the callback binds the identity after the ID token checks pass, inside the same transaction that creates the membership and consumes the invitation. `revoke_sessions` lives in `identity`.

## Files

`apps/api/src/skillforge/organizations/`, `identity.py`, `config.py` (`member_invitation_ttl_hours`, alias `MEMBER_INVITATION_TTL_HOURS`, default 168, bounded 1–720), `.env.example`, `services.load_principal`, one migration, `tests/integration/test_members.py`, `test_authorization_matrix.py` probes, `docs/api/API_DESIGN.md`, `docs/architecture/DATABASE_DESIGN.md`, `docs/security/THREAT_MODEL.md`.

## Risks

- Account takeover through a forwarded link: mitigated by single use, expiry and the verified-email guard. The guard is mandatory: a sign-in without `email_verified = true` or with a different email fails with a `login_error` code and leaves the invitation unused.
- Race between two accepts: the invitation is consumed with `UPDATE … WHERE used_at IS NULL RETURNING`, so only one wins.
- Lock-out: last-administrator and self-change guards.

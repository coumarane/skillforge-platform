# Spec: staff members and invitations

- Spec id: `specs/001-staff-members-and-invitations`
- Issues: #14 (E3-01, US-010); used by #15 (teams), #17 (suspend organization), #55 (member screens)
- Phase: 1
- Backlog id: E3-01
- Status of this document: draft for owner approval. Task status lives on the GitHub issues.

Owner direction (2026-12-19): staff join through verified invitations bound to an immutable OIDC issuer and subject. Email matching alone never grants access.

## Outcome

An Organization Administrator invites a colleague with one or more staff roles. The colleague accepts by signing in through the organization's identity provider; from then on their membership is bound to that identity's issuer and subject, which never change. The administrator can change roles, suspend, reactivate and remove members. Suspending or removing a member ends their sessions in that organization at once. Every change is audited with actor and target.

## Decisions

1. **Identity is `(issuer, subject)`.** `users.issuer` and `users.subject` are written once, when the user row is created, and a database trigger refuses any later update. Sign-in already resolves users by this pair (`identity.complete_login`); it never resolves by email.
2. **Joining requires all of:** possession of an unexpired, unused, unrevoked invitation token; a completed OIDC sign-in whose ID token passes the existing checks (signature, issuer, audience, nonce, expiry); and `email_verified = true` with the verified email equal to the invited email (case-insensitive). The email check is mandatory and cannot be turned off; an identity provider that does not assert `email_verified` cannot be used to join. It is an additional guard against a forwarded link, not the identity: the binding is to issuer and subject.
3. **No account is created except by accepting an invitation.** A sign-in with an unknown `(issuer, subject)` and no invitation still fails with `no_account`.
4. **An identity already linked to a user is reused.** If the accepting identity already has a user row (for example a member of another organization), the new membership is added to that user. An invitation never re-binds an existing membership to a different identity.
5. **Tokens** are 32 random bytes, URL-safe, shown once, stored only as SHA-256 hashes, single use, valid for `MEMBER_INVITATION_TTL_HOURS` (default 168, that is 7 days; accepted range 1–720, otherwise startup fails). The candidate `INVITATION_TTL_HOURS` setting is separate and unchanged. The token never appears in an API URL: the join page posts it in a body.
6. **Roles** assignable through invitations and role changes are the organization roles `organization_administrator`, `challenge_author`, `recruiter`, `interviewer`, `auditor`. `candidate` and Platform Administrator are refused (422). Role sets are validated against `permissions.ROLE_PERMISSIONS`, so a Recruiter can never be given `challenges.solutions.read` through this flow.
7. **The last active Organization Administrator** cannot be suspended, removed or lose that role (409 `urn:skillforge:problem:last-administrator`). Members cannot suspend or remove themselves (409 `urn:skillforge:problem:self-change`).
8. **Session revocation** is one primitive, `identity.revoke_sessions(session, *, user_id, organization_id, reason)`, which sets `revoked_at` on that user's sessions whose active organization is that organization, and audits the count. #17 (suspend organization) reuses it with `user_id=None`.
9. **Defence in depth:** `load_principal` treats a session whose active organization membership is not `active` as unauthenticated (401) and revokes it, so a missed revocation still cannot be used.
10. **Role changes** take effect on the next request (permissions are loaded per request); no session is revoked.

## Acceptance criteria

- An administrator creates an invitation with email, optional display name and roles; the response (201) contains the accept URL once; the database holds only the token hash.
- Accepting with a valid token and a matching verified email creates (or reuses) the user by `(issuer, subject)`, creates or reactivates the membership with the invited roles, marks the invitation used, and signs the member in with that organization active (or the picker, per #7).
- Accepting fails, issues no session and audits the attempt when the token is unknown, expired, used or revoked (`login_error=invitation_invalid`), or when the verified email is missing or different (`login_error=invitation_email_mismatch`).
- A second accept with the same token fails.
- Updating `users.issuer` or `users.subject` fails at the database.
- A sign-in with an unknown identity and no invitation still fails with `no_account`.
- Suspending a member revokes their sessions for that organization; their next request is 401. Reactivating restores access at next sign-in.
- Removing a member sets status `removed`, revokes sessions and keeps the row for audit; the member can be invited again.
- `PUT /members/{id}/roles` replaces the role set; candidate or platform roles are 422; removing the last administrator is 409.
- Each change writes an audit event with actor, target membership and organization: `member.invited`, `member.invitation_revoked`, `member.joined`, `member.roles_changed` (old and new roles), `member.suspended`, `member.reactivated`, `member.removed`, `auth.sessions_revoked` (count). Audit metadata never contains tokens; invited emails appear only in `member.invited`.
- Other staff see the reduced member DTO (display name and roles; no email).
- Cross-tenant: an id from another organization returns 404 for every route.
- Integration tests cover each criterion under forced RLS; the authorization matrix covers the new routes.

## API contract

`docs/api/API_DESIGN.md` §3 "Organizations and people" lists the routes. Request and response models follow §1 "Request validation and code layout".

| Operation | Request | Success | Errors |
| --- | --- | --- | --- |
| `POST /member-invitations` | `{ email, displayName?, roles: string[1..5] }` | 201 `{ id, email, roles, expiresAt, acceptUrl }` | 422 role or email invalid; 409 `already-member` when an active membership for that email's linked user exists |
| `GET /member-invitations` | `?status=pending\|used\|revoked\|expired` | 200 page of `{ id, email, roles, invitedBy, expiresAt, status }` | — |
| `POST /member-invitations/{id}:revoke` | — | 204 | 404; 409 when used |
| `POST /auth/login:invitation` (public) | `{ token }` | 200 `{ authorizationUrl }` | 404 `invitation-invalid` (same answer for unknown, expired, used, revoked) |
| `GET /members` | `?status=`, pagination | 200 page | — |
| `GET /members/{id}` | — | 200 `{ id, userId, displayName, email, roles, status, joinedAt }` | 404 |
| `PUT /members/{id}/roles` | `{ roles: string[1..5] }` | 200 member | 422; 409 last-administrator |
| `POST /members/{id}:suspend` | `{ reason? }` | 200 member | 409 last-administrator, self-change |
| `POST /members/{id}:reactivate` | — | 200 member | 409 when removed |
| `DELETE /members/{id}` | — | 204 | 409 last-administrator, self-change |

New `login_error` codes on the callback redirect: `invitation_invalid`, `invitation_email_mismatch`. New problem types: `urn:skillforge:problem:last-administrator`, `urn:skillforge:problem:self-change`, `urn:skillforge:problem:already-member`, `urn:skillforge:problem:invitation-invalid`.

Rate limits for `POST /auth/login:invitation` come from #13.

## Data model

Cite `docs/architecture/DATABASE_DESIGN.md`; one Alembic migration.

- New table `member_invitations`: `id`, `organization_id` (FK), `email` (citext or lower-cased text), `display_name`, `roles text[]` (checked against `roles.key`), `token_hash text UNIQUE`, `invited_by uuid` (FK users), `expires_at`, `used_at`, `accepted_user_id` (FK users), `revoked_at`, `created_at`. RLS: organization-scoped like other tenant tables, forced.
- `oidc_login_requests` gains `member_invitation_id uuid NULL`.
- `skillforge_lookup_member_invitation(p_hash text)`: `SECURITY DEFINER`, fixed `search_path`, returns the invitation row for the hash; executable only by `skillforge_app` (pattern of `skillforge_lookup_invitation`), because acceptance happens before a tenant is set.
- Trigger `users_identity_immutable`: `BEFORE UPDATE OF issuer, subject ON users` raises when either value changes.
- `organization_memberships.status` already allows `invited`, `active`, `suspended`, `removed`; `invited` stays unused (invitations live in their own table).

## Security notes

- Threats: T-06 (invitation replay), T-35 (callback substitution) and a new entry for account takeover through a forwarded staff invitation, mitigated by decisions 2 and 5.
- The accept URL is shown to the administrator once and sent by mail when #29/#54 provide delivery; until then it is copied manually.
- Logs and audit never contain the token or its hash.

## Out of scope

Teams (#15), organization suspend (#17), screens (#55), mail delivery (#29, #54), SCIM or directory sync, custom roles (Phase 4), and platform administration (#12).

## Owner decisions (recorded 2026-12-19)

1. The verified-email match is required in addition to the immutable issuer and subject link. It is not configurable.
2. Invitation lifetime is 7 days by default and configurable through `MEMBER_INVITATION_TTL_HOURS`.

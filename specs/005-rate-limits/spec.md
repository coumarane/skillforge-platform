# Spec: rate limits on login and invitation redemption

- Spec id: `specs/005-rate-limits`
- Issues: #13 (E2-07)
- Phase: 1
- Backlog id: E2-07
- Requirements: NFR-SEC-003; threats T-06, T-08
- Status of this document: approved 2026-12-19. The limits below promote the proposed defaults in `docs/api/API_DESIGN.md` §5. Task status lives on the GitHub issues.
- ADRs: 0005, 0006

## Outcome

Excess login, callback, and invitation-redemption attempts receive 429 and a problem body with `Retry-After`.

## Functional requirements

- Count attempts in Valkey.
- Key by hashed IP, and also by invitation token hash on redeem.
- Do not store raw IPs or tokens in the counter key or logs.

## Technical design

| Route | Limit |
| --- | --- |
| `GET /auth/login` and `GET /auth/callback` | 20 per minute per IP hash |
| `POST /invitations:redeem` | 10 per minute per IP hash and 10 per minute per invitation hash |
| `POST /auth/login:invitation` | 10 per minute per IP hash |

Counters use `INCR` plus `EXPIRE` on first increment. A Valkey outage fails closed with 503 `urn:skillforge:problem:unavailable` on these public routes.

## API contract

429 `urn:skillforge:problem:rate-limited` with `Retry-After` in seconds. The body does not say whether an invitation exists.

## Data model

No PostgreSQL change. Valkey keys: `rl:{route}:{ip_hash}` and `rl:redeem:{token_hash}`.

## Security and tenant isolation

Public routes have no tenant yet. Limits apply before token lookup so a flood cannot become an oracle. Candidate and staff sessions are unchanged.

## Error handling

429 when over limit. 503 when the counter store is unavailable. Other errors stay as they are.

## Acceptance criteria

- The 21st login start from one IP hash in a minute is 429 with `Retry-After`.
- The 11th redeem from one IP hash, or of one invitation hash, is 429.
- A 429 body is `application/problem+json` and does not echo the token.
- Tests use a disposable Valkey or the worktree stack, never a shared production store.

## Automated testing

Integration tests that exceed each limit and assert status, problem type, and `Retry-After`. A unit test hashes the key material.

## Dependencies

#2 done.

## Operational considerations

Limits are settings with the defaults above. Changing a default is configuration, not a schema change.

## Out of scope

Draft and submit limits land with the attempt issues. Workspace limits wait for Phase 2.

# ADR 0003: Technology stack and version baseline

- Status: Accepted, with owner choices left open
- Date: 2026-12-17
- Deciders: Phase 0 architecture baseline
- Versions checked: 2026-12-17

## Context

The product prompt specifies the stack. Phase 0 records a compatible baseline so Phase 1 pins lockfiles instead of discovering major versions ad hoc. Floating container tags are forbidden.

## Decision

| Area | Baseline | Notes |
| --- | --- | --- |
| Node.js | 24 LTS (24.24.x line) | Supported through April 2028. Node 26 LTS exists and is newer; 24 is the conservative app runtime. |
| Next.js | 16.5.3 or later 16.5 patch | Active LTS line. A security release landed on 16.5.2 immediately before this baseline. |
| React | 19.3.x | Required by the Next.js line we pin. |
| TypeScript | Current 5.x stable at lock time | Strict mode. |
| Tailwind CSS | 4.3.x | 4.3.5 was current on this date. |
| Python | 3.13 | Supported through October 2029. Fall back to 3.12 if Celery or a driver fails the Phase 1 resolution check, and amend this ADR. |
| FastAPI | 0.168.x | 0.168.2 on this date. |
| Pydantic | 2.14.x | 2.14.4 on this date. |
| SQLAlchemy | 2.1.x | 2.1.10 on this date. Requires Python 3.11+. |
| PostgreSQL driver | psycopg 3.3.x | |
| Alembic | 1.20 line, exact pin at lock time | Migrations only. |
| Celery | 5.7.x | 5.7.0 states Python 3.11+ and is the last 5.x line intended to support 3.11. |
| PostgreSQL | 17 | Keycloak 26.8 also supports 18. 17 is the application baseline. |
| Keycloak | 26.8.3 or later 26.8 patch | Own database. |
| Redis protocol | Valkey 8.x as the default server | See owner choice below. Client is redis-py 8.2.x, which speaks the protocol. |
| Object storage | S3 API, MinIO locally | ADR 0011. |
| UI kit | shadcn/ui copied into the repo | |
| Tests | Pytest, Vitest, Playwright | |
| Packaging | uv, npm lockfiles | |

Exact versions are pinned when the first `uv.lock` and `package-lock.json` are generated. This table is the range those locks must land in, or the ADR must change.

### Owner choices still open

1. **Valkey versus Redis.** Redis 8's license is not an OSI license (RSALv2 / SSPL dual licensing). Valkey speaks the Redis protocol and is BSD-licensed. Application code targets the protocol. The default image is Valkey. An operator may substitute Redis if their counsel accepts the license. This is a proposed default inside an accepted ADR.
2. **Terraform CLI versus OpenTofu.** Configuration should stay Terraform-compatible. Terraform is BSL. The CLI is chosen before the first real apply. Phase 1 does not require an apply.
3. **Python 3.13 versus 3.12** if the lockfile or test suite fails.

## Consequences

- Phase 1 starts with a resolution spike before feature work piles on.
- We do not adopt Next.js canary.
- We do not adopt Python 3.15 for the first release even though it is supported upstream; the library matrix is calmer on 3.13.

## Alternatives considered

- Python 3.12 as the primary. Still acceptable as the fallback. 3.13 gives a longer overlap with Celery 5.7.
- Node.js 26 LTS. Viable, and newer than we need for the first pin.
- Redis as the only named server. Rejected as the default because of the license, not because of a protocol gap.

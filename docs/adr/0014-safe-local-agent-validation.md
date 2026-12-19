# ADR 0014: Safe local agent coordination and disposable validation

- Status: Accepted by the owner on 2026-12-19, after validation by Claude Code
- Date: 2026-12-18
- Deciders: Owner (acceptance); Codex (implementation, now inactive); Claude Code (validation)
- Scope: Developer tooling only; product architecture and execution gate unchanged

## Context

Review 001 identified unsafe test database defaults, a nonexclusive ownership check, weak scanning and conflicting runtime ports. Local tooling must fail closed without adding a distributed coordination service or modifying application domain behavior.

## Decision

Use human-approved issue assignments with operator, agent and session UUID. An OS advisory lock serializes machine-local reservations; a persistent issue reservation and Git branch checks reject duplicate worktrees. Human serialization is required across machines and OS users. GitHub comments are not locks. Offline implementation/claims are refused when authorization cannot be checked.

Integration tests create fresh Testcontainers PostgreSQL instances rather than accept arbitrary database URLs. Verify container ownership/port and actual server/database/login identity before destructive operations. Unit tests have no database fixture. Testcontainers cleanup is allowed only for owned test resources.

Local development uses unique Compose projects and dynamic loopback ports. Gitleaks and CI linters use reviewed pinned releases; downloaded archive hashes are checked before execution. The optional pre-contract stage is explicit; a committed OpenAPI document activates schema and live drift checks.

## Consequences

Docker is required for integration tests; absence is a failure, not a skip. Tests and local development are isolated. Coordination remains limited to one OS user per machine and requires human discipline across machines. Cleanup refuses ambiguous merges; squash branch deletion requires separate human handling. Production credentials and candidate execution remain forbidden.

The runtime image distribution blocker and client smoke-test limits remain in the remediation report. No new cloud service, orchestrator, Spec Kit installation, license choice or product architecture is introduced.

## Alternatives

Arbitrary named test databases were rejected: naming alone does not establish safety. Redis/distributed claims were rejected without a demonstrated need. Force-removing worktrees and inferring squash merges from tracking branches were rejected. A full OpenAPI validator was selected over a JSON parser; no canonical contract was invented.

## Validation (2026-12-19)

Each control was checked in the code at `main` `10e62ae`. `pytest scripts/tests` passed (30 tests).

| Control | Evidence |
| --- | --- |
| Human-approved assignment with operator, agent and session UUID | `scripts/worktrees/manage.py` `assignment()`: exactly one block in the issue body, exact assignee, UUID session, open issue; tests in `scripts/tests/test_worktrees.py` |
| Local exclusivity | `issue_lock()` uses a non-blocking `flock` on a never-unlinked inode in a `0700` directory owned by the user; `test_concurrent_claim` |
| Duplicate worktree refusal | A persistent reservation plus local and remote-tracking branch checks in `create()` |
| Offline refusal | Any `gh` failure raises and the operation is refused; `test_api_failure` |
| Disposable integration database | `tests/database_safety.py` requires `SKILLFORGE_TEST_DATABASE=container`; `integration/conftest.py` starts a labelled Testcontainers PostgreSQL, checks the label and a single loopback port, and verifies database, login and `system_identifier` before destructive SQL |
| No database in unit tests | Unit tests have no database fixture; `tests/test_database_safety.py` |
| Docker absence fails | No skip path in the integration fixtures; a missing Docker raises |
| Isolated local development | `scripts/dev/environment.py`: `skillforge-<uuid>` Compose project, generated passwords, every port published on `127.0.0.1` with port `0` |
| Pinned, checksum-verified tools | `scripts/ci/tools.json` pins versions and SHA-256; `install-tools.py` refuses a mismatch |
| Contract stage | `scripts/ci/check-openapi.py` activates schema and drift checks only when `apps/api/openapi.json` exists |
| Cleanup refuses ambiguous merges | `remove()` requires ancestry into local `main` before `git branch -d` |

Findings, none of which blocks acceptance. They are tracked in #75:

- `main` now allows only squash merges, so `--delete-merged-branch` will always refuse. That is the documented behavior: a human deletes the local branch.
- Reservations stay until the assignment is released. The reservation for #2 remained after #2 merged because its block was never released. It was removed under its lock on 2026-12-19, after checks. The owner releases blocks with `scripts/worktrees/assign.py --release` (#74).
- The integration fixtures give the application role a fixed password inside the disposable container. The fixed application-role password is tracked in #69.
- The Deciders line named Codex, which is inactive this cycle. Acceptance is the owner's.

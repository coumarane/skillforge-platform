# ADR 0014: Safe local agent coordination and disposable validation

- Status: Proposed for independent review; implementation authorized by the owner remediation request
- Date: 2026-12-18
- Deciders: Owner remediation authorization; Codex implementation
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

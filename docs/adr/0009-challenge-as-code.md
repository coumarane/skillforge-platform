# ADR 0009: Challenge as Code

- Status: Accepted
- Date: 2026-12-17
- Deciders: Phase 0 architecture baseline

## Context

Authors need reusable, reviewable challenges. Git is the review tool they already trust. The running platform needs a database row the attempt can pin, including immutability and tenant isolation. Two sources of truth would drift.

Confidential tests and solutions must survive import and export without becoming public because a manifest flag said so.

## Decision

The database is the store of record. A versioned YAML package (`apiVersion: skillforge.io/v1`) is the interchange format, implemented in Phase 3.

The package layout is `challenge.yaml`, `README.md`, `starter/`, `setup/`, `tests/`, `policies/`, and `solutions/`. Visibility is determined by directory. `tests/`, `policies/`, `solutions/`, and `setup/` are confidential regardless of any field inside the archive.

Phase 1 stores the same concepts in PostgreSQL using the type registry's Pydantic models, so Phase 3 import maps fields instead of inventing a parallel challenge.

Published versions are immutable. Imports create a new version. They do not rewrite a published digest.

The CLI is a client of the schema and the API. It is not a second scoring engine.

## Consequences

- Authors can review a diff in Phase 3.
- Until Phase 3, authoring is the web UI and the API. That is acceptable for knowledge items.
- Import rejects path traversal and mismatched visibility.
- Schema changes are versioned. Breaking YAML changes bump the `apiVersion`.

## Alternatives considered

- Git repository as the only store, read at attempt start. Rejected. Tenant permissions, immutability under an open attempt, and confidential ACLs are harder if the repo is the live dependency.
- A proprietary binary package. Rejected. YAML and a directory are enough and are reviewable.

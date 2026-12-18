# ADR 0002: Monorepo layout and when packages appear

- Status: Accepted
- Date: 2026-12-17
- Deciders: Phase 0 architecture baseline

## Context

The product sketch showed `apps/web`, `apps/api`, `apps/worker`, and several packages. Empty packages become fictional architecture. Some of those packages would also duplicate the OpenAPI contract or the domain model.

## Decision

Use one repository.

- `apps/web` holds the Next.js application, created in Phase 1.
- `apps/api` holds the Python control plane, including the Celery entrypoint, created in Phase 1.
- The worker is the same image and a different command until sandbox dependencies must not ship in the API image. At that point add an image target, not a copy of the domain.
- `challenges/` holds Challenge as Code packages starting in Phase 3, with the first real example, not with empty folders now.
- `infrastructure/` is created with the first Compose file, Helm chart, or Terraform module.
- Do not create `packages/shared-types` until a generator produces types from OpenAPI and a second consumer needs them. Hand-maintained duplicates are rejected.
- `packages/evaluation-engine` and `packages/sandbox-providers` are extracted from `apps/api` only when a second runtime links them. Until then they are modules inside the API package so the strategy and provider interfaces still exist as code boundaries.

Phase 0 creates documentation and Cursor rules only.

## Consequences

- The repository stays small enough to understand.
- Extraction later is a move, guided by an import the API image should not have.
- Contributors resist adding a package "for cleanliness" without a second consumer.

## Alternatives considered

- Polyrepo per app. Rejected. Cross-cutting changes to an attempt and its UI would span reviews for no ownership benefit yet.
- Create every directory from the sketch in Phase 0. Rejected. Empty trees drift.

# ADR 0004: Multi-tenancy and tenant isolation

- Status: Accepted
- Date: 2026-12-17
- Deciders: Phase 0 architecture baseline

## Context

The first deployments are self-hosted, often for one organization. The product must still be sellable later as multi-tenant SaaS without a new data model. Isolation failures are in the critical threat register (T-03, T-04).

## Decision

Use one shared schema and a required `organization_id` on tenant-owned rows.

Enforce isolation twice:

1. Application services scope every query by the organization on the authenticated session.
2. PostgreSQL row-level security is enabled and forced for the application role, using transaction-local settings.

Candidate sessions add a candidate-scope predicate so two candidates in one organization cannot read each other.

Platform administrators manage tenant lifecycle and do not receive a global bypass. Content access is break-glass, audited, and time bounded.

A user may hold memberships in several organizations. The active organization is part of the session and is selected explicitly when more than one membership is active.

Separate databases per tenant are not the Phase 1 model. The schema does not forbid a later move of a large tenant to a dedicated database if an operator needs it. That move would be a new ADR.

## Consequences

- SaaS and single-tenant installs share one codebase and one migration line.
- A missing `SET LOCAL` fails closed only if RLS is actually on and the app role cannot bypass it. Tests must use that role.
- Cross-tenant foreign keys are a design bug. Constraints stay inside the tenant.
- Noisy neighbors are an availability problem, handled later with quotas and database limits, not with a schema-per-tenant tax now.

## Alternatives considered

- Schema per tenant. Stronger blast radius, costly migrations, easy to get wrong in connection pools. Rejected for the first commercial shape.
- Database per tenant. Best isolation, worst operability at small scale. Deferred.
- Application filters only. Rejected. One missed predicate is a breach. RLS is the second line, not the only line.

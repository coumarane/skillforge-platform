# Agent guide

This file is the operating guide for humans and coding agents working in `skillforge-platform`.

## Current phase

The owner approved all implementation phases on 2026-12-18. Do not stop between phases to ask for approval.

Implement in dependency order: Phase 1 control plane, then practical execution, then advanced challenge types, then enterprise features. Do not enable untrusted code execution until the security checklist passes. Do not provision paid cloud resources. The license is still unset.

## Product constraints that do not drift

- SkillForge is a standalone platform. Do not integrate CTFd or take a dependency on it.
- The control plane is a modular monolith. Do not introduce microservices, Kafka, or a service mesh without a new ADR that demonstrates the requirement.
- Authorization is enforced on every backend operation. The browser is never the authority.
- Published challenge versions are immutable. Attempts keep the version they started with.
- The assessment timer is server-authoritative.
- Hidden tests, solutions, and trusted evaluators are not mounted into candidate-controlled environments.
- The evaluation engine does not trust results produced only inside a candidate-controlled process.
- AI output is advisory and cannot by itself decide a score or a hiring outcome.
- Candidate personal data stays inside the owning organization.
- A Kubernetes namespace is not a sufficient boundary for untrusted candidate code.
- Do not provision paid cloud infrastructure without explicit approval.
- Do not commit secrets, tokens, or real `.env` files.
- Do not push or publish unless the owner asks.
- Do not claim a feature is complete without running the relevant verification, and do not invent test results.
- The license is unset. Do not add a `LICENSE` file that selects one.

## Where decisions live

| Question | Document |
| --- | --- |
| What the product must do | `docs/product/SOFTWARE_REQUIREMENTS_SPECIFICATION.md` |
| What to build next | `docs/product/PRODUCT_BACKLOG.md` and `docs/product/IMPLEMENTATION_ROADMAP.md` |
| How the system is shaped | `docs/architecture/SYSTEM_ARCHITECTURE.md` |
| Why a technical choice was made | `docs/adr/` |
| How to change the database | `docs/architecture/DATABASE_DESIGN.md` and `.cursor/rules/database-migrations.mdc` |
| How to expose behavior | `docs/api/API_DESIGN.md` |
| How to keep tenants and candidates safe | `docs/security/` |

If implementation and a document disagree, fix both in the same change. Do not leave the docs behind "for later" on a behavior change.

## Confirmed requirements and proposed decisions

The owner's prompt is the confirmed product scope. Items marked **Proposed** in the ADRs and architecture docs are recommendations made during Phase 0. Do not silently replace a proposed decision with a different one. Write a new ADR or amend the existing one and call out the change.

Proposed defaults that later phases should follow until the owner overrides them:

- External candidates enter through a single-use invitation token and receive a scoped session.
- Organization staff sign in with OIDC. Phase 1 uses Keycloak. Entra ID is the same adapter, scheduled with enterprise SSO.
- The default Redis-protocol distribution is Valkey, because current Redis releases are not OSI-licensed.
- Free-text and rubric criteria do not produce an official score until a person submits one.
- Assessment reports are not publishable while mandatory manual criteria are unscored.
- Default candidate retention is 180 days after the assessment event closes, configurable per organization.
- Phase 1 challenges belong to one organization. There is no shared public catalog yet.
- Practical code execution stays off until the numbered checklist in `docs/security/SECURITY_ARCHITECTURE.md` is approved.

## Implementation rules once a phase is approved

- Inspect existing files before editing them. Do not overwrite unrelated work.
- Prefer a vertical slice over a layer spread across the whole system.
- Keep domain logic out of HTTP handlers and React components.
- Dependency direction is inward: API adapters depend on application services, which depend on domain types. Infrastructure implements interfaces owned by the application.
- No circular imports between modules.
- Database schema changes go through Alembic only. Do not call `create_all()` in production or tests that claim to cover migrations.
- Pin dependencies and commit lockfiles when application code starts. Container images use digest or explicit version tags, never `latest`.
- New behavior needs acceptance criteria and automated tests at the level described in `docs/operations/TESTING_STRATEGY.md`.
- Logs are structured JSON. Do not log candidate source, tokens, secrets, or full invitation URLs.
- Tenant context is taken from the authenticated session, never from an unchecked client header.

## Module boundaries

When code exists, place it in these domains. A module may call another only through its public application service.

`identity`, `organizations`, `candidates`, `challenges`, `assessments`, `invitations`, `submissions`, `evaluation`, `workspaces`, `reporting`, `notifications`, `audit`, `administration`.

## Verification

Phase 0 is complete when the documents listed in the roadmap's definition of done exist and agree with each other. Later phases are complete when their acceptance tests pass. UI work is verified in a browser, not by a single screenshot.

## Commit and review

Use [Conventional Commits](https://www.conventionalcommits.org/). See `CONTRIBUTING.md`. Agents create commits only when the owner asks.

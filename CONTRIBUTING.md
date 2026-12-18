# Contributing

SkillForge is in Phase 0. Documentation changes are in scope. Application code waits for approval of the next phase. See `AGENTS.md`.

## Ground rules

- Read the relevant design document before changing behavior that already has a spec.
- Keep requirements, architecture, API, data model, and backlog aligned in the same change when a decision shifts.
- Record a significant technical choice in `docs/adr/`. Use the next number and the template in `docs/adr/README.md`.
- Do not commit secrets. `.env` is ignored. `.env.example` contains names and local placeholders only.
- Do not provision cloud infrastructure from this repository without explicit approval.
- Do not add a license file until the owner selects a license.

## Branches and commits

Use short-lived branches. The default branch is `main`.

Commit messages follow Conventional Commits:

```text
<type>(<scope>): <imperative summary>

<why, when the subject is not enough>
```

Types: `docs`, `feat`, `fix`, `refactor`, `test`, `build`, `ci`, `chore`, `perf`, `revert`.

Examples:

```text
docs(adr): record Valkey as the default Redis-protocol broker
feat(attempts): reject submissions after the server deadline
fix(rls): set organization context inside the transaction
```

The subject explains why the change exists more than it lists files. Do not commit generated lockfile churn without the dependency change that caused it.

## Pull requests

Use the checklist below in the pull request body.

```markdown
## Summary
- What changed and why.

## Requirements
- SRS or backlog IDs:

## Test plan
- [ ] Unit or migration tests
- [ ] Authorization or tenant-isolation checks, when data access changed
- [ ] API contract check, when the HTTP surface changed
- [ ] Browser pass, when UI behavior changed

## Risks
- Security, privacy, or migration notes.
```

A review looks for: tenant isolation, authorization on the server, immutable published challenge versions, no secret leakage, tests that match the risk, and documentation updates.

## Code conventions

These apply when implementation starts.

- TypeScript is strict. No `any` unless a boundary justifies it in a one-line comment.
- Python functions and public data structures are type-annotated. Ruff formats and lints. Mypy runs on the application package.
- Names are domain words already used in the docs: organization, challenge version, assessment, event, assignment, attempt, submission, evaluation, workspace.
- Errors are explicit. Do not swallow exceptions. API errors use the problem document in `docs/api/API_DESIGN.md`.
- Configuration comes from the environment. There is no second config dialect hidden in code defaults for secrets.

## Database changes

- One Alembic revision per logical change.
- Expand and contract when a migration cannot safely rewrite a populated table in one step.
- Enable row-level security in the same change that adds a tenant-owned table.
- Review the migration against `docs/architecture/DATABASE_DESIGN.md`.

## Security changes

Behavior that touches authentication, authorization, invitations, file upload, evaluation, or workspaces needs a threat-model check. If the threat model is no longer accurate, update it in the same pull request.

Practical candidate-code execution cannot be enabled by a feature pull request alone. It requires the numbered checklist in `docs/security/SECURITY_ARCHITECTURE.md`.

## Documentation

Write in plain sentences. Mark each non-obvious statement as a confirmed requirement or a proposed decision. Do not describe unfinished work as shipped.

## Reporting security issues

Follow `SECURITY.md`. Do not file a public issue containing exploit detail.

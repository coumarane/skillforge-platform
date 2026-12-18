---
name: implement-feature
description: Implement one approved feature issue. Use when a GitHub issue assigns you a feature and any required spec is already in specs/.
---

# Implement one approved feature issue.

## Purpose

Implement one approved feature issue.

## Preconditions

- The issue number is known and you are the only assignee.
- The human-approved assignment block names your operator, agent and unique session UUID.
- Ownership can be verified online; no conflicting session is authorized.
- Required spec, plan, and API or data notes exist when the change needs them.

## Required context

`AGENTS.md`, the issue, `docs/product/SOFTWARE_REQUIREMENTS_SPECIFICATION.md`, relevant ADRs, and `docs/api/API_DESIGN.md` or `docs/architecture/DATABASE_DESIGN.md` when those surfaces change.

## Execution procedure

1. Read the issue and the spec. Stop if an accepted ADR would be contradicted.
2. Verify ownership and create the worktree with the explicit operator, agent and session arguments in `docs/agents/WORKFLOW.md`. If resuming your own reserved worktree, verify it instead of creating it again. Never implement on main.
3. Implement the smallest vertical slice that meets the acceptance criteria.
4. Update the SRS, API design, data model, and backlog in the same change when behavior changes.
5. Add or update tests at the level in `docs/operations/TESTING_STRATEGY.md`.
6. Fill the pull request template with real evidence.

## Validation requirements

Run the API lint, type, and test commands when API code changes. Verify UI behavior in a browser when the UI changes. Do not claim success from a screenshot alone.

## Security constraints

Enforce authorization on the server. Keep answer keys and hidden tests out of candidate responses. Do not enable execution. Do not log tokens or submission bodies.

## Expected output

A branch, test results and a reviewable diff linked to the issue. Commit, push or open a remote pull request only when authorized. Provide a handover when stopping before merge.

## Completion criteria

The issue acceptance criteria are met, docs match the code, and the pull request template is complete.

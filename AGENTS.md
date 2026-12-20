# SkillForge agent guide

SkillForge is a standalone, self-hosted technical assessment platform. The repository is the source of project knowledge. Do not rely on another agent's conversation, memory, or private notes.

The historical bootstrap prompt is `docs/prompts/MASTER_PROMPT.md`. Reading it does not restart Phase 0 and does not reopen a decision already recorded in an ADR or superseded by a later owner instruction.

Product implementation phases were approved on 2026-12-18. Continue them in dependency order. Do not enable untrusted code execution until the checklist in `docs/security/SECURITY_ARCHITECTURE.md` passes. Do not provision paid cloud resources. The license is unset. Do not install GitHub Spec Kit or change GitHub repository administration until the owner approves that specific action.

## Architectural principles

Follow the accepted ADRs in `docs/adr/`. In particular: modular monolith, no CTFd, shared-schema tenancy with forced row-level security, server-authoritative time, immutable published challenge versions, and advisory-only AI. A Kubernetes namespace is not an isolation boundary for candidate code.

## Technology stack

The pinned baseline is [ADR 0003](docs/adr/0003-technology-stack.md). Local runtime today is Python 3.13, FastAPI, PostgreSQL 17, Next.js 16, and React 19. Execution stays off.

## Required documentation

| Question | Document |
| --- | --- |
| What the product must do | `docs/product/SOFTWARE_REQUIREMENTS_SPECIFICATION.md` |
| What to build next | `docs/product/PRODUCT_BACKLOG.md`, `docs/product/IMPLEMENTATION_ROADMAP.md` |
| Current high-level status | `docs/project/PROJECT_STATUS.md` |
| How the system is shaped | `docs/architecture/SYSTEM_ARCHITECTURE.md` |
| Why a choice was made | `docs/adr/` |
| How behavior is exposed | `docs/api/API_DESIGN.md` |
| How data changes | `docs/architecture/DATABASE_DESIGN.md` |
| How tenants stay safe | `docs/security/` |
| How agents collaborate | `docs/agents/COLLABORATION.md` |
| How a change is built and reviewed | `docs/agents/WORKFLOW.md` |
| Which tools and MCP examples exist | `docs/agents/TOOLING.md` |

If behavior and a document disagree, fix both in the same change.

## Engineering standards

Inspect existing files before editing. Keep domain logic out of HTTP handlers and React components. Schema changes go through Alembic only. Pin dependencies and commit lockfiles. Logs are structured JSON and must not contain tokens, answer keys, or submission bodies. Tenant context comes from the authenticated session.

Module names: `identity`, `organizations`, `candidates`, `challenges`, `assessments`, `invitations`, `submissions`, `evaluation`, `workspaces`, `reporting`, `notifications`, `audit`, `administration`.

## Security requirements

Authorization is enforced on the server. Cross-tenant access returns 404. Invitation tokens and session ids are stored as hashes. Confidential tests and solutions stay out of candidate views. Official scores never trust a candidate-controlled process. AI output cannot set an official score. Details and the execution checklist are in `docs/security/`.

## Testing requirements

Follow `docs/operations/TESTING_STRATEGY.md`. Do not claim a feature is complete without the relevant verification, and do not invent results. UI behavior is verified in a browser. Quality gates are in `.github/workflows/` and `docs/agents/TOOLING.md`. Do not disable or bypass them.

## Git workflow

Trunk-based development targeting protected `main`, short-lived branches, and dedicated worktrees. Branch names are `feat/ISSUE-description`, `fix/ISSUE-description`, `docs/ISSUE-description`, `chore/ISSUE-description`, or `refactor/ISSUE-description`. Commits use Conventional Commits. Under the sole-agent model of 2026-12-20, Claude Code commits, pushes and squash-merges after the required checks pass; otherwise humans merge and agents commit or push only when the owner asks. The live ruleset is in `docs/operations/REPOSITORY_GOVERNANCE.md`. Procedure: `docs/agents/WORKFLOW.md` and `CONTRIBUTING.md`.

## Agent collaboration rules

GitHub Issues are authoritative for ownership and progress. One active implementation owner per issue. Do not start an issue owned by someone else without explicit coordination. Do not keep a second task-status list. Specs, when used, live in `specs/NNN-feature-name/` and do not override the SRS or ADRs. Full protocol: `docs/agents/COLLABORATION.md`. Skills: `.agents/skills/`. Operating model since 2026-12-20: Claude Code is the sole active engineering agent and owns the full lifecycle, including validated squash merges; the independent-agent review is waived this cycle and replaced by self-review, which is never called independent review. Cursor and Codex keep their configuration and receive no work. See `docs/agents/SOLE_AGENT_MODE_2026-12-20.md`. The 2026-12-19 model and the temporary Cursor autonomous mode are superseded. Order of work: `docs/project/PHASE1_IMPLEMENTATION_PLAN.md`.

## Definition of done

A change is done when its issue acceptance criteria pass, the relevant automated gates pass, docs and ADRs match the behavior, security constraints for the touched area still hold, and the pull request template is filled with actual evidence. Phase exit criteria remain in `docs/product/IMPLEMENTATION_ROADMAP.md`.

## Handover requirements

A handover lives on the GitHub issue or pull request, using `.agents/templates/handover.md`. It includes the issue, agent identity, branch, commit SHA, completed work, modified components, actual validation, decisions, limitations, dependencies, and the next action. Another agent must be able to continue from the repository and GitHub alone.

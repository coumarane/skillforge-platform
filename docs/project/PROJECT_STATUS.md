# Project status

| | |
| --- | --- |
| Updated | 2026-12-21 |
| Product version | 0.1.0-rc.1 (release candidate; tag `v0.1.0-rc.1`, GitHub pre-release) |
| License | Unset. Do not add a `LICENSE` file. |

This page is high-level status only. Active task ownership and progress live on GitHub Issues and pull requests, not here.

## Where the work stands

The Phase 0 product and architecture baseline is in `docs/`. The collaboration foundation is in `docs/agents/` and `AGENTS.md`.

A local control plane and a staff/exam UI exist under `apps/`. The original implementation reported 13 API tests and a manual browser flow. Independent remediation evidence, including disposable PostgreSQL tests, lives in [the remediation report](../reviews/001-remediation-report.md). Historical browser results are not treated as an independent rerun. That is not a completed Phase 1. Staff sign in through OIDC with Keycloak in the local stack (issue #2). The web app has a design system with light and dark themes (issue #3). Staff with several organizations choose and switch the active one (issue #7). Staff work inside an application shell whose navigation follows the role in the active organization (issue #4). Organization administrators manage members from `/orgs/[slug]/settings/members` (issue #55) and teams from `/orgs/[slug]/settings/teams` (issue #159). Challenge authors draft, preview and publish Phase 1 items from `/orgs/[slug]/challenges` (issue #56). Authors can also submit a draft for review, archive a published version, duplicate a challenge into a new draft, draft a new version of the same challenge, record prerequisites on a draft, set named rubric criteria and confidential notes, choose multiple-choice scoring, set challenge metadata and categories, and attach challenge assets (issues #162, #170, #171, #177, #178, #201 and #202). Recruiters build templates, edit a draft template, mark items mandatory or optional, open asynchronous or live windows and read completion counts from `/orgs/[slug]/events` (issues #57, #158, #191, #195 and #196). Candidates take an assessment in the examination shell at `/exam/[attemptId]`, read instructions as sanitized Markdown, can download the public assets for the current item, and can export their own data (issues #58, #183, #215 and #216). Authors preview the same sanitized rendering. Interviewers see automated criterion scores with strategy and evidence, score free text, record follow-up notes, choose which comments to publish, and publish reports with descriptive skill listings from `/orgs/[slug]/reports` (issues #59, #203, #204 and #205). Auditors read the audit log, and administrators export a candidate, from `/orgs/[slug]/audit` and `/orgs/[slug]/candidates` (issue #60). Recruiters create and edit candidate profiles, and withdraw or archive a candidate, from the candidates screen (issues #161 and #184). Organization administrators place and release a legal hold from that screen (issue #190). Recruiters list and create job positions from `/orgs/[slug]/candidates/positions` (issue #176). Recruiters invite candidates from an open event, cancel or reschedule a window, and the Playwright path covers invite, take, score and publish (issues #62 and #157). A second invitation for a candidate already assigned on that event returns 409 (issue #217). Organization administrators edit the retention period and its activation, region, invitation lifetime, quotas, the privacy notice URL and the staff-only purpose note from `/orgs/[slug]/settings` (issues #150 and #206). Invitation mail includes the organization name, the assessment title, the retention period only when the organization has activated automatic deletion, and the privacy notice URL when one is stored. Recruiters close an open event, which starts retention without deleting candidate data (issue #151). Every API route declares its access, and the authorization matrix covers permission routes, signed-in session routes, and the examination-shell attempt read (issues #10 and #61). The web client reuses one Idempotency-Key when the same mutation is retried (issue #160). The API and worker write structured JSON logs (issue #228). The Phase 1 completion and independent review snapshot is [SKILLFORGE_PHASE1_COMPLETION.md](../reports/SKILLFORGE_PHASE1_COMPLETION.md). Organization administrators delete a candidate from the candidates screen; the worker anonymizes the candidate (issues #53 and #242). Automatic retention deletion is off by default and runs only for an organization that activated it with a period (issue #232). Platform administrators need a second factor, and break-glass grants are time-bounded, revocable and audited in both chains (issues #12 and #245). Outbox consumers retry with bounded exponential backoff and dead-letter (issue #226). Playwright checks accessibility with axe-core and layout at three widths (issue #234). A local performance baseline and a UAT environment with an owner checklist exist (issues #235 and #236); the owner's Phase 1 walkthrough has not happened yet. Several hardening changes closed the last three security follow-ups (issues #246, #247 and #248):

- platform administrator sessions have a maximum age, an idle timeout and a recent-MFA requirement;
- candidate erasure works only from the candidate's immutable id;
- erasures are re-applied after a backup restore from a ledger kept outside the restore boundary.

Untrusted code execution is off.

Since 2026-12-20, Claude Code has been the sole active engineering agent. It implements the work and squash-merges after the required checks pass; see `docs/agents/SOLE_AGENT_MODE_2026-12-20.md`. The 2026-12-19 model and the temporary autonomous mode are superseded. The order of work is `docs/project/PHASE1_IMPLEMENTATION_PLAN.md`, and the latest full assessment is `docs/project/STATUS_HANDOVER_2026-12-19.md`. The product roadmap and backlog remain `docs/product/IMPLEMENTATION_ROADMAP.md` and `docs/product/PRODUCT_BACKLOG.md`.

## In force

- The `main` ruleset requires pull requests, `api`, `web` and `quality`, squash merges, up-to-date branches, resolved conversations, zero required approvals and no bypass. Details: `docs/operations/REPOSITORY_GOVERNANCE.md`.

## Not in force yet

- GitHub Project board. The local recommendation is `docs/project/GITHUB_PROJECT.md`. Applying it changes the remote and waits for approval.
- GitHub Spec Kit. See [ADR 0013](../adr/0013-specification-driven-development.md).
- Production deployment, paid cloud, and a connected production database or cluster.

## Remote

The Git remote used for the initial push is `https://github.com/coumarane/skillforge-platform.git`. The original product prompt names the `skillforge-labs` organization. That move has not been made.

## Collaboration remediation

The owner authorized correction of all 11 independent review findings. Local controls and regression tests are implemented on `fix/review-001-collaboration-foundation`; remote CI enforcement, live MCP connections, and cross-client discovery are not certified. The original configured MinIO release pull failed during remediation. Local stacks now default to a pullable digest. See the review and remediation reports for dispositions. No remote changes were made.

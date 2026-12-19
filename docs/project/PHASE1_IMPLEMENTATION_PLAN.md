# Phase 1 implementation plan

| | |
| --- | --- |
| Approved operating model | 2026-12-19 (owner) |
| Baseline | `main` at `10e62ae` |
| Maintained by | Claude Code (technical lead) |

This plan orders the open Phase 1 issues and says who implements and who reviews them. It stores no status. GitHub Issues are authoritative for ownership, progress and acceptance criteria; when this plan and an issue disagree, the issue wins and the plan is corrected. The roles are defined in `docs/agents/COLLABORATION.md`. The repository state behind this plan is in [the 2026-12-19 status report](STATUS_HANDOVER_2026-12-19.md).

## How an issue moves

1. **Specify (Claude Code).** If the issue lists a specification task below, Claude Code completes it first: the contract goes into `docs/api/API_DESIGN.md`, `docs/architecture/DATABASE_DESIGN.md`, an ADR, or `specs/NNN-name/` when it spans several issues. The issue body gets the refined acceptance criteria. Decisions marked *owner* wait for the owner's approval. Specification work happens on the issue it unblocks, while that issue's assignment block names `claude-code`; it lands as a documentation pull request that says `Refs #N`, not `Closes #N`. A task that spans several issues is done on the first issue listed for it.
2. **Assign (owner).** After the specification is merged, the owner releases the `claude-code` block and writes a new `skillforge-assignment` block naming `cursor` and a new session UUID.
3. **Implement (Cursor).** Cursor creates the worktree with `scripts/worktrees/new-worktree.sh`, implements, runs the gates in `docs/agents/TOOLING.md`, verifies UI in a browser, and opens the pull request with real evidence.
4. **Review (Claude Code).** Claude Code reviews with the `review-code` skill against the issue's criteria, adds `security-audit` where marked, and records the result on the pull request. Cursor resolves findings on the same branch.
5. **Merge (owner).**

Temporary exception, 2026-12-19: while [autonomous mode](../agents/AUTONOMOUS_MODE_2026-12-19.md) is active, Cursor may specify, assign through `scripts/worktrees/assign.py`, implement and squash-merge. Independent Claude Code review stays deferred. The five steps above resume when the owner ends that mode.

## Specification tasks for Claude Code

| Task | What it settles | Issues it unblocks | Owner approval |
| --- | --- | --- | --- |
| S1 | API conventions for new and rebuilt routes: Pydantic request and response models, 422 problem body with `errors[]`, where new domain code lives (a module package per `AGENTS.md` module name instead of growing `services.py`), and the access declaration from `authorization.py`. | Every issue that adds or changes an API route | Approved 2026-12-19. Written in `docs/api/API_DESIGN.md` §1. |
| S2 | Members and sessions: member states, invite flow and how an invited staff member's OIDC identity is linked on first sign-in, role assignment rules, a single session-revocation primitive reused by organization suspend, audit actions, routes. | #14, #15, #17, #55 | Approved 2026-12-19: verified invitation, immutable issuer and subject link, and a mandatory verified-email match; invitations last 7 days by default, configurable. Written in `specs/001-staff-members-and-invitations/`. |
| S3 | Platform administration and break-glass: how a platform administrator without a membership signs in, break-glass reason, duration and audit, what it opens (threat T-20). | #12 | Direction approved 2026-12-19: dedicated platform administration, MFA, least privilege, audited emergency access. The specification needs owner approval. |
| S4 | Rate limits: Valkey-backed counters, keys (hashed IP, account, invitation), limits and windows, `429` problem body with `Retry-After`. | #13 | No |
| S5 | Organization settings: retention period (default 180 days), legal hold, data region, quota document, branding fields; who may change each. | #16, #18, #53 | No |
| S6 | Candidates: profile and job position fields, candidate status transitions, how invitations attach to profiles. | #28, #29, #30, #31 | No |
| S7 | Challenge type registry and scoring strategy registry (ADR 0010): per-type config models, candidate projection, strategy interface, timeout, evidence row; removal of the `if type_key` chain. Written in `specs/002-challenge-types-and-scoring-strategies/`. | #19, #20, #21, #22, #42, #43, #44 | No |
| S8 | Asynchronous evaluation under ADR 0006, retained by the owner on 2026-12-19: scoring runs only in background workers. Defines retry, idempotency and failure handling, the submit response the exam shell relies on, and idempotent submit. | #37, #45, #46, #58 | No (within ADR 0006) |
| S9 | Audit: chain verification method and the paginated, organization-scoped audit read API. Written in `specs/003-audit-trail-integrity/`. | #51, #60 | No |
| S10 | Issue refinement: rescope #61, verify-or-close #63, and mark prototype-backed issues (#23, #35, #36, #47) as "verify, then fill gaps". | #23, #35, #36, #47, #61, #63 | No |
| S11 | Notifications and mail: outbox-driven sending, Mailpit locally, template ownership between #29 and #54. | #29, #54 | No |
| S12 | Object storage layout (ADR 0011): public and confidential prefixes, presigned access, scanning. | #24 | No |
| S13 | Assessment templates, events and assignments contract, including the live/async mode flag and cancel/reschedule. | #32, #33, #34, #39, #40, #41, #57 | No |
| S14 | Report draft, publish and candidate view contract; CSV and grouping fields. | #47, #48, #49, #50, #59 | No |
| S15 | Candidate export format and an asynchronous, idempotent deletion workflow driven by retention, with legal hold, audit and privacy safeguards (direction approved 2026-12-19). | #52, #53 | **Yes**: deletion is destructive |

Owner decisions not tied to one issue (2026-12-19):

- ADR 0014 is accepted, after its controls were validated against the code. Its four minor findings are tracked in #75.
- Repository governance is approved. The configuration and the ruleset for `main` are recorded with #74.
- The license stays unset.

## Technical debt

Found during the 2026-12-19 review. `services.py` has no issue of its own: under S1, new code goes into module packages and existing code moves out when an issue rebuilds it.

| Issue | Priority | When | Implementation | Review |
| --- | --- | --- | --- | --- |
| #69 the application database role is created with a fixed password | P0 | Before any shared deployment | Cursor | Claude Code (+ security-audit) |
| #70 CORS too broad and API docs public outside local development | P0 | Before any shared deployment | Cursor | Claude Code (+ security-audit) |
| #67 typed request models and 422 validation for existing routes | P1 | After S1, before new routes | Cursor | Claude Code |
| #68 honour `Idempotency-Key` on idempotent POSTs | P1 | Before #37 | Cursor | Claude Code |
| #74 unique CI job names and the owner assignment script | P0 | Before the ruleset on `main` | Claude Code | Owner |

## First implementation batch for Cursor

These need no specification task and do not overlap:

| Issue | Why first | Review focus |
| --- | --- | --- |
| #65 dev cleanup bug | Small; every merge hits it | Cleanup never touches another project's or the system temp root |
| #63 dependency and secret scanning | Probably already met; verify and close, or narrow | Evidence against each criterion |
| #64 backup and restore drill | Independent; documentation plus a local drill log | The log shows a restored attempt row; no production RPO claim |

Claude Code works on S1, S2, S7 and S9 in parallel, because they unblock the most work (#14, #19, #42, #51, then #20, #21, #29, #55). The second batch is expected to be #51, #14, #19 and #28 once their specifications are approved.

Assignment blocks: the owner records them with `scripts/worktrees/assign.py` (#74), which keeps the superseded block in the issue's history. A `claude-code` block on an issue whose specification is merged is released, and a new block names `cursor` and a new session.

## Issues

Waves follow the dependency graph: an issue can start when its dependencies are merged and its specification task is done. Priority and complexity are the backlog's values.

| # | Title | Pri | Cx | Wave | Depends on (open) | Specification first (Claude Code) | Acceptance criteria (issue body is authoritative; refinement in bold) | Implement | Review |
|---|---|---|---|---|---|---|---|---|---|
| #12 | platform administration and break-glass (E2-06) | P0 | M | 0 | — | S1, S3 | Platform admin creates an organization. Submission read without break-glass is denied and audited. | Cursor | Claude Code (+ security-audit) |
| #13 | rate limits on login and invitation redemption (E2-07) | P0 | S | 0 | — | S1, S4 | Excess attempts receive 429 and a problem body. | Cursor | Claude Code (+ security-audit) |
| #14 | members, invite staff, suspend, revoke sessions (E3-01) | P0 | M | 0 | — | S1, S2 | Suspended member's next request is unauthorized. Audit contains actor and target. | Cursor | Claude Code (+ security-audit) |
| #16 | retention setting, region, quota document (E3-03) | P0 | S | 0 | — | S1, S5 | Default retention is 180 days. Values round-trip through the API. | Cursor | Claude Code |
| #19 | type registry and Pydantic config models for Phase 1 types (E4-01) | P0 | M | 0 | — | S1, S7 | Unknown `type` is rejected. Core attempt service has no `if type ==` chain. Adding a fixture type in a test does not require editing the attempt aggregate. **Add: per-type Pydantic config models; `create_challenge` has no `if type_key` branches after this change.** | Cursor | Claude Code |
| #28 | candidate profile and job position (E5-01) | P0 | M | 0 | — | S1, S6 | Profile is invisible to a second organization in the RLS test. | Cursor | Claude Code |
| #51 | append-only audit, hash chain columns (E9-01) | P0 | M | 0 | — | S1, S9 | Application role has no `UPDATE` or `DELETE` on `audit_events`. A tampered hash fails a verifier test. **Add: a chain verification check (CLI or test) and a paginated, organization-scoped audit read API.** | Cursor | Claude Code (+ security-audit) |
| #63 | dependency and secret scanning in CI (E11-03) | P0 | S | 0 | — | S10 | The workflow runs on pull requests. Documented exceptions have an expiry. **Verify Gitleaks, pip-audit and npm audit on pull requests against the criteria; close if met, otherwise narrow to the gap.** | Cursor | Claude Code |
| #64 | backup and restore drill on local volumes, documented (E11-04) | P1 | S | 0 | — | — | A written drill log shows a restored attempt row. This does not claim a production RPO has been met. | Cursor | Claude Code |
| #65 | environment cleanup fails when Node leaves files in its temp directory | P1 | XS | 0 | — | — | Cleanup removes its own temp directory, including Node files, and never another project's. **Fix `environment.py cleanup` to remove its own temp directory recursively, never another project's.** | Cursor | Claude Code |
| #15 | teams (E3-02) | P1 | S | 1 | #14 | S1, S2 | Team and members are organization-scoped. | Cursor | Claude Code |
| #17 | suspend organization (E3-04) | P0 | S | 1 | #14 | S1, S2 | Suspended org rejects new sessions and new attempts. Audit remains readable to platform audit permission. | Cursor | Claude Code (+ security-audit) |
| #18 | branding fields stored, UI deferred (E3-05) | P2 | S | 1 | #16 | S1, S5 | JSON fields validate and are unused by the Phase 1 candidate UI. | Cursor | Claude Code |
| #20 | draft single-choice, multiple-choice, true/false (E4-02) | P0 | L | 1 | #19 | S1, S7 | Correct answers are omitted from any response serialized for `attempts.take`. | Cursor | Claude Code |
| #21 | free text and scenario with rubric criteria (E4-03) | P0 | M | 1 | #19 | S1, S7 | Criteria weights persist on the version. Confidential author notes are not in the candidate DTO. | Cursor | Claude Code |
| #29 | invitation token, mail, scoped session (E5-02) | P0 | L | 1 | #28, #14 | S1, S6, S11 | Raw token is not stored. Second redeem fails. Session cannot list other candidates. Mailpit receives the message in local compose. | Cursor | Claude Code (+ security-audit) |
| #31 | candidate status transitions (E5-04) | P0 | S | 1 | #28 | S1, S6 | Illegal transitions return 409. Withdrawn candidate cannot start a new attempt. | Cursor | Claude Code |
| #42 | strategy interface, registry, timeout, evidence row (E7-01) | P0 | M | 1 | #19 | S1, S7 | A strategy that exceeds its timeout is stored as `timed_out` and does not leave the attempt in `evaluating`. | Cursor | Claude Code |
| #55 | organization member screens (E10-03) | P0 | M | 1 | #14 | S2 | Browser flow covers invite and suspend. | Cursor | Claude Code |
| #22 | categories, skills, tags, difficulty, duration, max score (E4-04) | P0 | M | 2 | #20 | S1, S7 | Difficulty is one of the four SRS values. | Cursor | Claude Code |
| #23 | review and publish; immutability trigger (E4-05) | P0 | M | 2 | #20 | S1, S10 | `UPDATE` of instruction body on a published row fails. A new version can be drafted from it. **Verify the existing publish route and freeze trigger against the criteria; add the review step.** | Cursor | Claude Code |
| #24 | public and confidential assets in separate object prefixes (E4-06) | P0 | M | 2 | #20 | S1, S12 | Candidate-scoped credentials, when introduced, cannot `GetObject` the confidential prefix. Phase 1 API never returns confidential keys to candidates. | Cursor | Claude Code |
| #30 | batch invite with per-row results (E5-03) | P1 | M | 2 | #29 | S1, S6 | One bad email does not erase successful rows. Each assignment id is distinct. | Cursor | Claude Code |
| #56 | challenge editor for Phase 1 types (E10-04) | P0 | L | 2 | #21 | — | Author can draft and publish a single-choice item in the browser. Preview does not show the answer key in the candidate frame. | Cursor | Claude Code |
| #25 | preview (E4-07) | P1 | S | 3 | #23 | S1 | Preview creates no attempt row. | Cursor | Claude Code |
| #26 | duplicate (E4-08) | P1 | S | 3 | #23 | S1 | Duplicate is a draft. Published source is unchanged. | Cursor | Claude Code |
| #27 | prerequisites recorded (E4-09) | P2 | S | 3 | #23 | S1 | Stored and returned to authors. Template assembly shows a warning. | Cursor | Claude Code |
| #32 | assessment template (E6-01) | P0 | M | 3 | #23 | S1, S13 | Only published versions attach. Weights must be > 0. | Cursor | Claude Code |
| #33 | event window, async and live mode flag (E6-02) | P0 | M | 4 | #32 | S1, S13 | Start outside the window is rejected. `live` does not enable observation in Phase 1; it records the mode. | Cursor | Claude Code |
| #34 | assignment per candidate (E6-03) | P0 | M | 5 | #33, #29 | S1, S13 | One candidate cannot open another assignment id. | Cursor | Claude Code |
| #39 | cancel and reschedule (E6-08) | P1 | S | 5 | #33 | S1, S13 | Cancel does not delete submitted attempts. | Cursor | Claude Code |
| #57 | template and event screens (E10-05) | P0 | M | 5 | #33 | S13 | Recruiter can build a two-item template and open a window. | Cursor | Claude Code |
| #35 | attempt snapshot, autosave, version conflict (E6-04) | P0 | L | 6 | #34 | S1, S10 | Snapshot stores version ids, weights, criteria, duration, and content hashes. Reload returns the last acknowledged draft. Stale version returns 409. **Verify existing snapshot freeze and draft-version conflict; fill gaps only.** | Cursor | Claude Code |
| #36 | server deadline and accommodation (E6-05) | P0 | M | 7 | #35 | S1, S10 | Deadline equals start plus duration plus accommodation. Client-supplied deadline is ignored. **Verify existing deadline and accommodation; fill gaps only.** | Cursor | Claude Code |
| #37 | confirm submit and idempotency (E6-06) | P0 | M | 7 | #35 | S1, S8 | Double submit with the same idempotency key returns the original result. Submit after deadline returns 409 and moves an open attempt to `expired`. **Add: the server honours `Idempotency-Key` using `idempotency_keys`; a replay returns the first response.** | Cursor | Claude Code (+ security-audit) |
| #40 | show tools and documentation policy (E6-09) | P1 | S | 7 | #35 | S1, S13 | Policy text is frozen in the snapshot. | Cursor | Claude Code |
| #41 | randomize item order at start (E6-10) | P1 | S | 7 | #35 | S1, S13 | Two attempts can differ in order. Each snapshot's order is stable across reload. | Cursor | Claude Code |
| #38 | expiry sweep (E6-07) | P0 | S | 8 | #36 | S1 | A due attempt that was not submitted becomes `expired` exactly once. | Cursor | Claude Code |
| #43 | exact match and multiple-answer strategies (E7-02) | P0 | M | 8 | #42, #37 | S1, S7 | All-or-nothing and proportional modes match the criterion config. Score is computed on the server. **Move `score_exact`/`score_multi` behind the #42 registry without changing results.** | Cursor | Claude Code |
| #44 | manual rubric (E7-03) | P0 | M | 8 | #42, #37 | S1, S7 | Reviewer id is stored. Previous manual row is retained. Official score is the latest submitted manual score. **Verify `add_manual_review` and the publish gate; add rubric completeness rules.** | Cursor | Claude Code |
| #58 | candidate examination shell (E10-06) | P0 | L | 8 | #37 | S8 | Refresh keeps drafts and the server deadline. Submit requires confirmation. Expired attempt cannot submit. Verified in a browser. **Replace the prototype `app/exam/invite/page.tsx` with the E10-06 shell.** | Cursor | Claude Code |
| #45 | outbox handoff from submit to evaluation (E7-04) | P0 | M | 9 | #43 | S1, S8 | Killing the worker after commit still results in an evaluation once the worker returns. **Depends on the S8 decision; until then keep scoring results identical.** | Cursor | Claude Code (+ security-audit) |
| #46 | attempt total from weights (E7-05) | P0 | S | 9 | #43, #44 | S1, S8 | Total equals the sum of official criterion scores. Unscored manual criteria leave the total incomplete, not zeroed silently, until the report rules in E8 apply. | Cursor | Claude Code |
| #61 | authorization matrix tests for every P0 permission (E11-01) | P0 | L | 9 | #58 | S10 | CI fails if a new route omits an authorization test. **Rescope: extend the matrix from #10 to routes added after it, and to the exam shell. Close if nothing remains.** | Cursor | Claude Code (+ security-audit) |
| #47 | report draft, publish gate, candidate view (E8-01) | P0 | M | 10 | #46 | S1, S10, S14 | Publish returns 409 while a mandatory manual criterion is unscored. Candidate sees only their published report. Report text states a person decides employment outcomes. **Verify existing publish/read; add the draft state.** | Cursor | Claude Code |
| #48 | skill grouping table (E8-02) | P1 | S | 11 | #47 | S1, S14 | Criteria with skills group in the report. No composite rank is displayed. | Cursor | Claude Code |
| #49 | CSV export (E8-03) | P0 | S | 11 | #47 | S1, S14 | CSV columns match the published figures. No solution column exists. | Cursor | Claude Code |
| #50 | template completion counts (E8-04) | P1 | S | 11 | #47 | S1, S14 | Counts include submitted, expired, and cancelled. No automatic shortlist. | Cursor | Claude Code |
| #52 | candidate export (E9-02) | P0 | M | 11 | #37, #47 | S1, S15 | Export JSON contains profile, submissions, and published scores for that candidate only. Action is audited. | Cursor | Claude Code (+ security-audit) |
| #54 | invitation and report mail templates (E9-04) | P0 | S | 11 | #29, #47 | S1, S11 | Templates include organization name. Local sink is Mailpit. | Cursor | Claude Code |
| #59 | rubric scoring and report screens (E10-07) | P0 | M | 11 | #44, #47 | S14 | Interviewer scores free text. Publish stays disabled until the rubric is complete. | Cursor | Claude Code |
| #53 | deletion and anonymization job (E9-03) | P0 | L | 12 | #16, #52 | S1, S5, S15 | Second run is a no-op. Legal hold skips the candidate. Email search no longer finds them. Audit event has no email. | Cursor | Claude Code (+ security-audit) |
| #60 | audit and export screens (E10-08) | P1 | M | 12 | #51, #52 | S9 | Auditor does not receive a control that fetches submission bodies. | Cursor | Claude Code |
| #62 | playwright path: invite, take, score, publish (E11-02) | P0 | L | 12 | #58, #59 | — | The test uses a disposable Keycloak user and a Mailpit link. It is not a screenshot-only check. | Cursor | Claude Code |

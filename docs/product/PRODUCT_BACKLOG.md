# Product backlog

| | |
| --- | --- |
| Status | Phase 0 baseline |
| Version | 0.1.0 |
| Date | 2026-12-17 |

This backlog is the ordered implementation list. Stories inherit acceptance detail from `USER_STORIES.md` when a `US-` id is present. Complexity: **S** up to 3 engineer-days, **M** up to 8 engineer-days, **L** 2–3 engineer-weeks, **XL** longer than 3 engineer-weeks. Priority **P0** blocks the phase exit. **P1** belongs in the phase after the walking skeleton. **P2** can move one phase later without changing the architecture.

Dependencies name other backlog IDs. "None" still assumes the phase is approved.

## Epic E1 — Engineering platform

**Phase 1. Outcome:** a developer can run the control-plane dependencies locally and CI can lint and test an empty application.

| ID | Feature / story | Pri | Deps | Cx | Acceptance criteria |
| --- | --- | --- | --- | --- | --- |
| E1-01 | uv workspace, API package skeleton, Ruff, Mypy, Pytest | P0 | None | M | `uv run pytest` and `uv run mypy` succeed on the skeleton. Python 3.13 is pinned unless ADR 0003 is amended. |
| E1-02 | Next.js app skeleton, strict TypeScript, Tailwind, Vitest | P0 | None | M | `npm test` and the typecheck script succeed. Next.js is pinned to the 16.5 line at 16.5.3 or a later 16.5 patch. |
| E1-03 | Docker Compose: PostgreSQL 17, Valkey, MinIO, Keycloak, Mailpit | P0 | E1-01 | M | Compose uses explicit image versions. No `latest` tag. `.env.example` matches the variables the processes read. |
| E1-04 | GitHub Actions: lint, typecheck, unit tests for web and API | P0 | E1-01, E1-02 | M | A pull request runs both jobs. Secrets are not echoed. |
| E1-05 | Conventional commit and PR template | P1 | None | S | Template matches `CONTRIBUTING.md`. |

## Epic E2 — Identity, tenancy, and RBAC

**Phase 1. Outcome:** a signed-in user acts inside one organization with server-enforced permissions.

| ID | Feature / story | Pri | Deps | Cx | Acceptance criteria |
| --- | --- | --- | --- | --- | --- |
| E2-01 | Settings, JSON logs, correlation id, RFC 9457 errors, health | P0 | E1-01 | M | Every error body has `type`, `title`, `status`, `correlationId`. Readiness fails when PostgreSQL is down. `/health` does not require a session. |
| E2-02 | Initial schema, `NOBYPASSRLS` app role, tenant GUC, RLS | P0 | E1-03 | L | A test using the app role and organization A cannot `SELECT` organization B's row. Missing tenant setting returns no tenant rows. |
| E2-03 | US-001 OIDC login and server session | P0 | E2-01, E1-03 | L | Cookie is `HttpOnly` and `Secure` outside local HTTP. Tokens are not in browser storage. Logout revokes the session row. |
| E2-04 | US-002 Membership and active organization | P0 | E2-03 | M | User with two memberships must select an org. Cross-org id returns 404. |
| E2-05 | Permission catalog, system roles, enforcement dependency | P0 | E2-04 | L | A handler without a declared permission fails the test suite. Role names match the SRS catalog. |
| E2-06 | US-003 Platform administration and break-glass | P0 | E2-05 | M | Platform admin creates an organization. Submission read without break-glass is denied and audited. |
| E2-07 | Rate limits on login and invitation redemption | P0 | E2-03 | S | Excess attempts receive 429 and a problem body. |

## Epic E3 — Organization management

**Phase 1.**

| ID | Feature / story | Pri | Deps | Cx | Acceptance criteria |
| --- | --- | --- | --- | --- | --- |
| E3-01 | US-010 Members, invite staff, suspend, revoke sessions | P0 | E2-05 | M | Suspended member's next request is unauthorized. Audit contains actor and target. |
| E3-02 | US-011 Teams | P1 | E3-01 | S | Team and members are organization-scoped. |
| E3-03 | US-012 Retention setting, region, quota document | P0 | E2-05 | S | Default retention is 180 days. Values round-trip through the API. |
| E3-04 | Suspend organization | P0 | E3-01 | S | Suspended org rejects new sessions and new attempts. Audit remains readable to platform audit permission. |
| E3-05 | Branding fields stored, UI deferred | P2 | E3-03 | S | JSON fields validate and are unused by the Phase 1 candidate UI. |

## Epic E4 — Challenge management (knowledge)

**Phase 1.**

| ID | Feature / story | Pri | Deps | Cx | Acceptance criteria |
| --- | --- | --- | --- | --- | --- |
| E4-01 | Type registry and Pydantic config models for Phase 1 types | P0 | E2-02 | M | Unknown `type` is rejected. Core attempt service has no `if type ==` chain. Adding a fixture type in a test does not require editing the attempt aggregate. |
| E4-02 | US-020 Draft single-choice, multiple-choice, true/false | P0 | E4-01 | L | Correct answers are omitted from any response serialized for `attempts.take`. |
| E4-03 | US-024 Free text and scenario with rubric criteria | P0 | E4-01 | M | Criteria weights persist on the version. Confidential author notes are not in the candidate DTO. |
| E4-04 | Categories, skills, tags, difficulty, duration, max score | P0 | E4-02 | M | Difficulty is one of the four SRS values. |
| E4-05 | US-021 Review and publish; immutability trigger | P0 | E4-02 | M | `UPDATE` of instruction body on a published row fails. A new version can be drafted from it. |
| E4-06 | Public and confidential assets in separate object prefixes | P0 | E1-03, E4-02 | M | Candidate-scoped credentials, when introduced, cannot `GetObject` the confidential prefix. Phase 1 API never returns confidential keys to candidates. |
| E4-07 | US-022 Preview | P1 | E4-05 | S | Preview creates no attempt row. |
| E4-08 | US-023 Duplicate | P1 | E4-05 | S | Duplicate is a draft. Published source is unchanged. |
| E4-09 | Prerequisites recorded | P2 | E4-05 | S | Stored and returned to authors. Template assembly shows a warning. |

## Epic E5 — Candidates and invitations

**Phase 1.**

| ID | Feature / story | Pri | Deps | Cx | Acceptance criteria |
| --- | --- | --- | --- | --- | --- |
| E5-01 | Candidate profile and job position | P0 | E2-05 | M | Profile is invisible to a second organization in the RLS test. |
| E5-02 | US-032 Invitation token, mail, scoped session | P0 | E5-01, E3-01, E1-03 | L | Raw token is not stored. Second redeem fails. Session cannot list other candidates. Mailpit receives the message in local compose. |
| E5-03 | US-033 Batch invite with per-row results | P1 | E5-02 | M | One bad email does not erase successful rows. Each assignment id is distinct. |
| E5-04 | Candidate status transitions | P0 | E5-01 | S | Illegal transitions return 409. Withdrawn candidate cannot start a new attempt. |

## Epic E6 — Assessments and attempts

**Phase 1. This is the product's core loop.**

| ID | Feature / story | Pri | Deps | Cx | Acceptance criteria |
| --- | --- | --- | --- | --- | --- |
| E6-01 | US-030 Assessment template | P0 | E4-05 | M | Only published versions attach. Weights must be > 0. |
| E6-02 | US-031 Event window, async and live mode flag | P0 | E6-01 | M | Start outside the window is rejected. `live` does not enable observation in Phase 1; it records the mode. |
| E6-03 | Assignment per candidate | P0 | E6-02, E5-02 | M | One candidate cannot open another assignment id. |
| E6-04 | US-040 Attempt snapshot, autosave, version conflict | P0 | E6-03 | L | Snapshot stores version ids, weights, criteria, duration, and content hashes. Reload returns the last acknowledged draft. Stale version returns 409. |
| E6-05 | US-034 Server deadline and accommodation | P0 | E6-04 | M | Deadline equals start plus duration plus accommodation. Client-supplied deadline is ignored. |
| E6-06 | US-041 Confirm submit and idempotency | P0 | E6-04 | M | Double submit with the same idempotency key returns the original result. Submit after deadline returns 409 and moves an open attempt to `expired`. |
| E6-07 | Expiry sweep | P0 | E6-05 | S | A due attempt that was not submitted becomes `expired` exactly once. |
| E6-08 | US-035 Cancel and reschedule | P1 | E6-02 | S | Cancel does not delete submitted attempts. |
| E6-09 | US-042 Show tools and documentation policy | P1 | E6-04 | S | Policy text is frozen in the snapshot. |
| E6-10 | Randomize item order at start | P1 | E6-04 | S | Two attempts can differ in order. Each snapshot's order is stable across reload. |

## Epic E7 — Evaluation

**Phase 1 for knowledge strategies.**

| ID | Feature / story | Pri | Deps | Cx | Acceptance criteria |
| --- | --- | --- | --- | --- | --- |
| E7-01 | Strategy interface, registry, timeout, evidence row | P0 | E4-01 | M | A strategy that exceeds its timeout is stored as `timed_out` and does not leave the attempt in `evaluating`. |
| E7-02 | US-060 Exact match and multiple-answer strategies | P0 | E7-01, E6-06 | M | All-or-nothing and proportional modes match the criterion config. Score is computed on the server. |
| E7-03 | US-061 Manual rubric | P0 | E7-01, E6-06 | M | Reviewer id is stored. Previous manual row is retained. Official score is the latest submitted manual score. |
| E7-04 | Outbox handoff from submit to evaluation | P0 | E7-02 | M | Killing the worker after commit still results in an evaluation once the worker returns. |
| E7-05 | Attempt total from weights | P0 | E7-02, E7-03 | S | Total equals the sum of official criterion scores. Unscored manual criteria leave the total incomplete, not zeroed silently, until the report rules in E8 apply. |

## Epic E8 — Reporting

**Phase 1 basic report.**

| ID | Feature / story | Pri | Deps | Cx | Acceptance criteria |
| --- | --- | --- | --- | --- | --- |
| E8-01 | US-062 Report draft, publish gate, candidate view | P0 | E7-05 | M | Publish returns 409 while a mandatory manual criterion is unscored. Candidate sees only their published report. Report text states a person decides employment outcomes. |
| E8-02 | Skill grouping table | P1 | E8-01 | S | Criteria with skills group in the report. No composite rank is displayed. |
| E8-03 | CSV export | P0 | E8-01 | S | CSV columns match the published figures. No solution column exists. |
| E8-04 | Template completion counts | P1 | E8-01 | S | Counts include submitted, expired, and cancelled. No automatic shortlist. |

## Epic E9 — Audit and privacy operations

**Phase 1.**

| ID | Feature / story | Pri | Deps | Cx | Acceptance criteria |
| --- | --- | --- | --- | --- | --- |
| E9-01 | US-004 Append-only audit, hash chain columns | P0 | E2-02 | M | Application role has no `UPDATE` or `DELETE` on `audit_events`. A tampered hash fails a verifier test. |
| E9-02 | US-080 Candidate export | P0 | E6-06, E8-01 | M | Export JSON contains profile, submissions, and published scores for that candidate only. Action is audited. |
| E9-03 | US-081 Deletion and anonymization job | P0 | E3-03, E9-02 | L | Second run is a no-op. Legal hold skips the candidate. Email search no longer finds them. Audit event has no email. |
| E9-04 | Invitation and report mail templates | P0 | E5-02, E8-01 | S | Templates include organization name. Local sink is Mailpit. |

## Epic E10 — Phase 1 web application

**Phase 1. Depends on the APIs it calls.**

| ID | Feature / story | Pri | Deps | Cx | Acceptance criteria |
| --- | --- | --- | --- | --- | --- |
| E10-01 | Design system: theme, type, focus, toasts, dialogs, empty and error states | P0 | E1-02 | M | Light and dark themes share tokens. A dialog traps focus. Status is not color-only. |
| E10-02 | Staff shell: organization switcher, navigation by role | P0 | E2-04, E10-01 | M | A candidate session never renders staff navigation. |
| E10-03 | Organization member screens | P0 | E3-01, E10-02 | M | Browser flow covers invite and suspend. |
| E10-04 | Challenge editor for Phase 1 types | P0 | E4-03, E10-02 | L | Author can draft and publish a single-choice item in the browser. Preview does not show the answer key in the candidate frame. |
| E10-05 | Template and event screens | P0 | E6-02, E10-02 | M | Recruiter can build a two-item template and open a window. |
| E10-06 | Candidate examination shell | P0 | E6-06, E10-01 | L | Refresh keeps drafts and the server deadline. Submit requires confirmation. Expired attempt cannot submit. Verified in a browser. |
| E10-07 | Rubric scoring and report screens | P0 | E7-03, E8-01, E10-02 | M | Interviewer scores free text. Publish stays disabled until the rubric is complete. |
| E10-08 | Audit and export screens | P1 | E9-01, E9-02, E10-02 | M | Auditor does not receive a control that fetches submission bodies. |

## Epic E11 — Phase 1 hardening

| ID | Feature / story | Pri | Deps | Cx | Acceptance criteria |
| --- | --- | --- | --- | --- | --- |
| E11-01 | Authorization matrix tests for every P0 permission | P0 | E2-05, E10-06 | L | CI fails if a new route omits an authorization test. |
| E11-02 | Playwright path: invite, take, score, publish | P0 | E10-06, E10-07 | L | The test uses a disposable Keycloak user and a Mailpit link. It is not a screenshot-only check. |
| E11-03 | Dependency and secret scanning in CI | P0 | E1-04 | S | The workflow runs on pull requests. Documented exceptions have an expiry. |
| E11-04 | Backup and restore drill on local volumes, documented | P1 | E1-03 | S | A written drill log shows a restored attempt row. This does not claim a production RPO has been met. |

## Epic E12 — Practical execution platform

**Phase 2. Blocked by the security acceptance gate.**

| ID | Feature / story | Pri | Deps | Cx | Acceptance criteria |
| --- | --- | --- | --- | --- | --- |
| E12-01 | Workspace aggregate, state machine, reconciliation worker | P0 | E11-01 | L | Every transition matches the sandbox design. Restart resumes from the last persisted state. |
| E12-02 | Container provider with gVisor or the approved equivalent | P0 | E12-01 | XL | Acceptance checklist in the threat model passes against the provider. Privileged mode and the Docker socket are absent. |
| E12-03 | US-050 Editor, files, terminal, reconnect | P0 | E12-02 | XL | Terminal uses a single-use realtime ticket. Refresh reconnects. Workspace expiry closes the session. |
| E12-04 | US-051 Public tests versus hidden tests | P0 | E12-02 | L | Hidden tests are not in the candidate container filesystem. A test proves a candidate path cannot read them. |
| E12-05 | US-070 Linux and programming strategies in the trusted plane | P0 | E12-04 | L | The official score ignores a candidate-written file that claims a perfect score. |
| E12-06 | Quota enforcement for concurrent workspaces | P0 | E3-03, E12-01 | M | The organization quota rejects provisioning above the limit. |
| E12-07 | Artifact collection and cleanup | P0 | E12-02 | M | Destroy is idempotent. A sweep deletes workspaces stuck past expiry. |
| E12-08 | Code review and Docker troubleshooting types | P1 | E12-05 | L | Each type documents its provider requirement. A type whose provider is missing cannot be published. |

## Epic E13 — Advanced challenges and Challenge as Code

**Phase 3.**

| ID | Feature / story | Pri | Deps | Cx | Acceptance criteria |
| --- | --- | --- | --- | --- | --- |
| E13-01 | `skillforge.io/v1` JSON Schema and package layout | P0 | E4-01 | M | Invalid packages fail validation with a path to the error. |
| E13-02 | US-072 CLI validate and package; API import | P0 | E13-01 | L | Round-trip preserves public and confidential partitions. |
| E13-03 | US-071 Kubernetes provider | P1 | E12-01 | XL | A second candidate cannot see the first candidate's namespace. Destroy removes it. |
| E13-04 | Terraform plan and Conftest strategies | P1 | E13-01 | L | Evaluation timeout is enforced. Candidate environment has no cloud credentials for the control plane. |
| E13-05 | CI/CD, Git, and security challenge types on an approved provider | P1 | E12-02 | L | Each type registers schema, submission, and strategy. |
| E13-06 | Diagram and system-design submissions | P1 | E10-06 | L | Diagram JSON is validated and size-limited. Scoring is manual in this phase unless a strategy is specified. |
| E13-07 | Randomized variants frozen into the snapshot | P2 | E6-04, E13-02 | M | The chosen variant id is stable for the attempt. |

Cloud account providers are **not** in this epic until the owner approves spend and the threat model has a cloud-account section marked accepted.

## Epic E14 — Enterprise capabilities

**Phase 4.**

| ID | Feature / story | Pri | Deps | Cx | Acceptance criteria |
| --- | --- | --- | --- | --- | --- |
| E14-01 | US-082 Live observation, disclosed and audited | P0 | E12-03 | XL | Observation with the disclosure flag off fails. Candidate UI names the observer. |
| E14-02 | Optional recording under retention | P1 | E14-01, E9-03 | L | Recording cannot start without disclosure. Deletion removes the recording object. |
| E14-03 | PDF export and skill radar chart | P1 | E8-01 | M | Chart data equals the published skill table. PDF contains no other candidate. |
| E14-04 | US-063 Comparison view | P1 | E8-02 | M | No single hire score is rendered. |
| E14-05 | Entra ID configuration guide and integration test against a fixture or tenant the owner provides | P0 | E2-03 | M | The application code path is the same OIDC adapter. No second session implementation. |
| E14-06 | Branding applied to the candidate shell | P1 | E3-05 | S | Logo and name come from the organization. Missing branding falls back to SkillForge. |
| E14-07 | Workspace cost attribution records | P2 | E12-01 | M | Records store provider, duration, and organization. They do not call a cloud billing API unless a later ADR says so. |
| E14-08 | US-083 Advisory AI evaluator, default off | P2 | E7-03 | L | Posting an advisory result does not change `official_score`. The feature flag defaults to disabled. |

## Dependency overview

```text
E1 → E2 → E3
       ↘ E4 → E6 → E7 → E8 → E10 → E11
       ↘ E5 → E6
E9 depends on E2 and E6 and E8
E12 depends on E11 and the security gate
E13 depends on E12
E14 depends on E11, and observation depends on E12
```

## Phase exit map

| Phase | Epics that must be P0-complete |
| --- | --- |
| 1 | E1–E11 P0 items |
| 2 | E12 P0 items and the signed security checklist |
| 3 | E13 P0 items |
| 4 | E14 P0 items |

P1 items are scheduled inside the phase after the walking skeleton and can slip to the next phase only with an explicit backlog edit. P0 items cannot slip without changing the roadmap exit criteria.

## Traceability

Every P0 story in Phase 1 maps to a `US-` id or to a platform story (E1, E2-01, E2-02, E2-05, E7-01, E7-04) that those user stories depend on. A new feature pull request names its backlog ID and the requirement IDs it implements.

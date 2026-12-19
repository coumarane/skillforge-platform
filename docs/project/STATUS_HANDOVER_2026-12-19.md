# SkillForge — implementation status and agent handover

| | |
| --- | --- |
| Prepared | 2026-12-19 |
| Repository | `coumarane/skillforge-platform` (https://github.com/coumarane/skillforge-platform.git) |
| Baseline | `main` at `10e62ae9dbac067cf6bfc6a7e352af7bdfcf80a4` (merge of PR #11) |
| Prepared by | claude-code, operator `coumarane` |
| Scope | Analysis only. No code, issue or GitHub setting was changed to produce this report. |

Everything here can be checked from the repository and GitHub. Where a statement is a judgment rather than a fact, it says so. Test counts are from the last local runs on the PR branches; CI results are from GitHub Actions.

## 1. Repository status

| Item | State |
| --- | --- |
| Current branch | `main`, clean, level with `origin/main` |
| HEAD | `10e62ae` "Merge pull request #11 from coumarane/feat/10-permission-enforcement" |
| Other branches | None locally or on the remote (each feature branch was deleted after merge) |
| Worktrees | Only the main checkout. Feature worktrees live in `../skillforge-worktrees/<branch>` while active. |
| Open pull requests | None |
| Merged pull requests | #1 collaboration-foundation remediation; #5 OIDC sign-in (issue #2); #6 design system (#3); #8 active organization (#7); #9 staff shell (#4); #11 route permission enforcement (#10) |
| Releases, tags, milestones | None. Product version in `docs/project/PROJECT_STATUS.md` is 0.1.0. |
| CI | Workflows `api`, `web`, `quality` in `.github/workflows/`. Latest runs on `main` (push of PR #11 merge, 2026-12-19 01:19 UTC): all success. PRs #6, #8, #9 and #11 were green at merge. |
| Branch protection | Not enabled on `main` (GitHub API: "Branch not protected"). Enabling it is a GitHub administration change that needs owner approval. |
| Ignored local files | `note.md` in the repository root is the owner's personal note and is gitignored. `.local/` holds per-worktree dev environments and tool binaries. |

Verification on the last merged change (PR #11, commit `168d2a6`):

| Suite | Result |
| --- | --- |
| API unit (`apps/api`: `uv run --locked pytest tests --ignore=tests/integration`) | 52 passed |
| API integration (`SKILLFORGE_TEST_DATABASE=container uv run --locked pytest tests/integration`) | 45 passed |
| Foundation regression (`pytest scripts/tests`) | 30 passed |
| Web (`apps/web`: `npm test`) | 135 passed; typecheck and production build pass |
| Gates | ruff, mypy (14 files), Gitleaks (worktree and history), doc links (77 files), shellcheck, actionlint, zizmor, pip-audit, npm audit, check-skills: pass. OpenAPI gate: PRE-CONTRACT (no committed document). |
| Browser | Issue #4: 104 Playwright + axe checks in light and dark (scratch script, not committed). No committed browser suite (E11-02, #62). |

## 2. Implementation status

Classification used below. **Done**: meets its backlog item's acceptance criteria, tested and merged through an issue. **Prototype**: code from the initial control-plane prototype that works end to end for one path but was not built against its backlog item and is not accepted. **Missing**: no implementation. A placeholder screen counts as missing.

### 2.1 Summary by module

| Module | Done | Prototype (partial) | Missing | Main files | Tests | Production ready |
| --- | --- | --- | --- | --- | --- | --- |
| Frontend | Design system with light/dark tokens (#3). Sign-in page. Organization picker. Staff shell with role navigation, switcher, mobile menu, candidate notice, server-side sign-in redirect (#4). | Admin-only "Quick assessment" form on the overview (publish question → event → invite → publish report). Exam page `app/exam/invite/page.tsx`. | All feature screens: members, challenge editor, templates/events, scoring/reports, audit/export are placeholders. No TanStack Query / React Hook Form / Zod (required by `.cursor/rules/frontend.mdc`). Strings not in a message module. | `apps/web/app/`, `components/`, `lib/`, `proxy.ts` | 135 Vitest | No |
| Backend platform | Settings, JSON logs, correlation id, RFC 9457 problem bodies, `/health`, `/ready`. | — | Request bodies are untyped `dict` (no Pydantic models): a missing field raises a 500 instead of a 422. FastAPI `/docs` and `/openapi.json` are exposed by default. | `main.py`, `config.py`, `errors.py` | unit + integration | No |
| Database | Alembic migrations 0001–0003; 38 tables; forced RLS; `NOBYPASSRLS` app role; immutability triggers for published challenge versions and attempt snapshots; `skillforge_staff_memberships()`. | — | No committed migration round-trip test in CI beyond upgrade-to-head in integration tests. | `apps/api/alembic/schema.sql`, `alembic/versions/` | integration (`test_flow.py`, `test_runtime_role_and_tenant_tables_are_restricted`) | No: see technical debt 3.4 |
| Authentication | OIDC code flow with PKCE, state and nonce against Keycloak; hashed server sessions; CSRF cookie + header; logout with provider end-session (#2). Local dev environments with generated realm and passwords. | Dev login (off unless `SKILLFORGE_DEV_LOGIN=true`, local only). | Login rate limits (E2-07, #13). Entra ID is configuration only (Phase 4). | `identity.py`, `scripts/dev/` | `test_identity.py`, `test_oidc.py` | No (rate limits, branch protection, secure deployment) |
| Authorization | Permission catalog and six organization roles checked against SRS §4.3; every route declares `requires`/`signed_in`/`public`; route inventory test; per-role integration matrix (#10). Platform admin adds only `platform.*`. | — | Break-glass (E2-06, #12). Interviewer solution scoping (no route reads solutions yet). | `authorization.py`, `permissions.py`, `services.require_any` | `test_authorization.py`, `test_authorization_matrix.py` | Core yes for current routes; overall no |
| Multi-tenancy | Shared schema, forced RLS on tenant tables, tenant context from the session, cross-tenant 404, active organization per session and switching (#7). | — | Organization suspend (E3-04, #17). | `db.apply_context`, `schema.sql`, `organizations.py` | `test_flow.py::test_cross_tenant_attempt_is_hidden`, `test_organizations.py` | Core yes; no deployment hardening |
| Organizations | Membership, active organization, demo seed of two organizations. | `teams`, `team_members` tables. | Member invite/suspend/revoke (E3-01, #14), teams API (#15), retention/region/quota (#16), suspend org (#17), branding fields (#18). | `organizations.py`, `services.seed*` | `test_organizations.py` | No |
| Challenge management | — | `POST /challenges` for single/multiple choice, true/false, free text; publish; immutable versions (trigger); candidate projection hides answer keys; challenge package validator (`cli.py validate`, `challenges/examples/`). | Type registry (#19), draft editing (#20), rubric criteria API (#21), metadata (#22), review workflow (#23), assets in object storage (#24), preview/duplicate/prerequisites (#25–#27). | `services.create_challenge`, `publish_version`, `logic.py` | `test_flow.py`, `test_logic.py` | No |
| Assessments and attempts | — | Event with one item and a window (`POST /events`); assignment per invitation; attempt start with frozen snapshot; autosave with version conflict; server deadline with accommodation; submit. | Templates (#32), mode flag (#33), proper assignment (#34), idempotent submit (#37: header sent, ignored by server), expiry sweep (#38), cancel/reschedule (#39), tools policy (#40), randomization (#41). | `services.start_attempt`, `save_draft`, `submit_attempt`, `candidate_view` | `test_flow.py` (deadline, immutability, scoring) | No |
| Candidates and invitations | — | Candidate row created at invitation; hashed single-use token; redemption issues a candidate-scoped session; `notifications` row written. | Candidate profile/job position (#28), real mail delivery (#29, #54), batch invite (#30), status transitions (#31). | `services.invite_candidate`, `redeem_invitation` | `test_flow.py` | No |
| Evaluation | — | Exact and multi-answer scoring; manual rubric review; score recompute; advisory AI suggestion helper (cannot set official score). | Strategy registry with timeout and evidence (#42, ADR 0010); asynchronous outbox handoff (#45, ADR 0006): today submit evaluates inside the request and marks the outbox row published; Celery task exists but is never enqueued. | `logic.py`, `services.evaluate_attempt`, `worker.py` | `test_logic.py`, `test_flow.py` | No |
| Reporting | — | Report publish (blocked until manual scoring completes) and candidate read of own published report. | Draft state (#47), skill grouping (#48), CSV (#49), completion counts (#50). | `services.publish_report`, `read_report` | `test_flow.py::test_manual_score_blocks_publication` | No |
| Audit and privacy | — | Hash-chained `audit_events` (prev/event hash) with UPDATE/DELETE revoked from the app role; `GET /audit-events` (latest 100); candidate JSON export; synchronous candidate erasure with `erasure_events`. | Chain verification and full audit API (#51), export per spec (#52), deletion job driven by retention (#53), mail templates (#54). | `services.audit`, `export_candidate`, `erase_candidate` | `test_flow.py` | No |
| Sandbox orchestration | — | Workspace spec validation and state machine in `logic.py`; `/attempts/{id}/workspace` and observation routes fail closed (`execution_enabled=false`). | Everything in Phase 2 (E12). Blocked by the security checklist in `docs/security/SECURITY_ARCHITECTURE.md`. | `logic.validate_workspace_spec`, `transition_workspace` | `test_flow.py::test_execution_and_observation_fail_closed` | No, by design |
| Administration | — | `platform_administrators` table; platform permissions. | Platform admin screens and API, break-glass (#12). A platform admin without an organization membership cannot sign in. | `services.load_principal` | unit | No |
| Infrastructure | Per-worktree local stack (PostgreSQL 17, Valkey, MinIO, Mailpit, Keycloak 26.8.3) via `scripts/dev/environment.py`; CI with pinned actions, secret scanning, dependency audits. | `infrastructure/docker`, root `docker-compose.yml`. | Deployment, Kubernetes/Helm/Terraform (fail-closed placeholders), backup drill (#64), branch protection. Default MinIO image could not be pulled; dev uses a pinned digest via `SKILLFORGE_DEV_MINIO_IMAGE`. | `scripts/dev/`, `scripts/ci/`, `.github/workflows/` | `scripts/tests` (30) | No |

### 2.2 Known defects

| Defect | Where | Tracked |
| --- | --- | --- |
| `environment.py cleanup` fails with "Directory not empty" because Node writes `node-compile-cache` into the environment's temp directory | `scripts/dev/environment.py` | #65 |
| Server ignores the `idempotency-key` header the web client sends; `idempotency_keys` table unused | `services.submit_attempt`, `lib/api.ts` | #37 |
| Untyped request bodies: a missing JSON field returns 500 instead of 422 | every POST/PUT handler in `main.py` | Not tracked (see 3.4) |
| Submit evaluates synchronously and writes the outbox row as already published | `services.submit_attempt` | #45 |
| `skillforge_app` role created with a fixed password `skillforge_app` in migration 0001 | `alembic/versions/0001_initial.py` | Not tracked (see 3.4) |
| ADR index table has a blank line before ADR 0014, which breaks the Markdown table | `docs/adr/README.md` | Not tracked |
| The TestClient emits a Starlette deprecation warning (`httpx` vs `httpx2`) | test dependency | Listed in `KNOWN_ISSUES.md` |

## 3. Architecture compliance

### 3.1 Current architecture

A modular monolith control plane: FastAPI (Python 3.13, uv) with PostgreSQL 17 under forced row-level security, a Celery worker on Valkey, Next.js 16.5.3 / React 19.3.1 / Tailwind 4.3.5 as a same-origin client (Next rewrites proxy `/api/v1/*` to the API; `proxy.ts` redirects signed-out browsers). Keycloak is the OIDC provider locally. Code execution is off.

### 3.2 Accepted ADRs and compliance

| ADR | Decision | Compliance |
| --- | --- | --- |
| 0001 Modular monolith | One deployable, modules by domain | Partial. Module names are agreed in `AGENTS.md`, but most domain logic is one 1,600-line `services.py`. `identity`, `organizations`, `authorization` and `permissions` are split out. |
| 0002 Monorepo | `apps/api`, `apps/web`, packages only when needed | Compliant |
| 0003 Technology stack | Pinned baseline | Compliant; lockfiles committed. Some owner choices open per the ADR. |
| 0004 Tenancy and RLS | Shared schema, forced RLS, `NOBYPASSRLS` role | Compliant; tested |
| 0005 Authentication | OIDC + server sessions + invitation entry | Compliant for staff and invitations; rate limits missing (#13) |
| 0006 Outbox and Celery | Evaluation off the request path through a transactional outbox | **Deviation**: evaluation runs inside submit; outbox rows are written already published; the Celery task is never enqueued (#45) |
| 0007 Sandbox isolation | Execution plane isolation; namespace is not a boundary | Compliant by absence: execution disabled, routes fail closed |
| 0008 Workspace provisioning | Provider interface, Coder evaluation | Not started (Phase 2) |
| 0009 Challenge as code | Declarative packages | Partial: validator and one example package; no import path |
| 0010 Strategy registry | Scoring strategies via a registry | **Deviation**: direct function calls and an `if type_key` chain in `create_challenge` (#19, #42) |
| 0011 Object storage | S3-compatible storage for assets | Not implemented; MinIO runs locally only (#24) |
| 0012 Advisory-only AI | AI never sets an official score | Compliant: `advisory_suggestion` only |
| 0013 Specs without Spec Kit | `specs/NNN-*` when needed | Compliant; no specs used so far |
| 0014 Safe local agent validation | Per-worktree environments, disposable validation | **Proposed, not accepted** ("Proposed for independent review") though the tooling is in daily use |

### 3.3 Decisions made since the baseline (documented, no ADR)

- Failed sign-ins land on `/sign-in?login_error=…` (`API_DESIGN.md`).
- `proxy.ts` redirects requests without a session cookie; it validates nothing (`FRONTEND_ARCHITECTURE.md`).
- Every route declares access through `authorization.py`; the route/access table is pinned by a test (`SECURITY_ARCHITECTURE.md` §4).
- Candidates are not granted the SRS's scoped `challenges.read`, `assessments.read` and `candidates.read`; the attempt view serves them (SRS §4.3 note, `permissions.SCOPED_NOT_GRANTED`).
- `skillforge_staff_memberships()` is `SECURITY DEFINER` so the organization picker can list memberships without loosening RLS (`DATABASE_DESIGN.md`).
- Event creation requires `assessments.schedule`.

Judgment: the route-declaration rule and the candidate-permission decision are significant enough to deserve an ADR if they are challenged; today they are recorded in the security architecture and SRS.

### 3.4 Technical debt and temporary workarounds

1. `services.py` is a 1,600-line module spanning challenges, assessments, attempts, evaluation, reporting and privacy. Splitting it into the agreed modules should happen as each epic is rebuilt, not as a big-bang refactor.
2. Untyped `body: dict` handlers; adopt Pydantic request models per route as each route is rebuilt.
3. Hard-coded `skillforge_app` password in migration 0001. Acceptable locally; production must set the password outside migrations.
4. CORS `allow_methods=["*"]`, `allow_headers=["*"]` with credentials; restrict to the methods and headers in use before deployment.
5. FastAPI `/docs` and `/openapi.json` exposed; no committed OpenAPI contract (gate reports PRE-CONTRACT).
6. Synchronous evaluation (ADR 0006 deviation).
7. Quick-assessment form on the admin overview is a stand-in for E10-04/05/07 screens; remove it when those land.
8. MinIO image pinned by digest via an environment variable because the release tag could not be pulled.
9. Browser verification uses scratch Playwright scripts outside the repository until #62.

### 3.5 Security boundaries

- Tenant boundary: forced RLS on tenant tables, tenant GUCs set from the server session only, cross-tenant 404, `NOBYPASSRLS` app role.
- Candidate boundary: candidate sessions come only from invitation redemption; they hold `attempts.take`, `reports.read` (own) and `candidates.export` (own), and never render staff UI.
- Answer keys: stripped from the candidate projection; append-only audit; confidential solution files kept out of candidate paths.
- Scoring trust boundary: official scores come from server-side strategies; AI is advisory.
- Execution: disabled; workspace and observation routes fail closed until the `SECURITY_ARCHITECTURE.md` checklist passes.
- Secrets: session and invitation tokens stored hashed; Gitleaks on worktree and history in CI.

### 3.6 Outstanding architectural questions

1. Accept, amend or reject ADR 0014 (currently proposed while in use).
2. Asynchronous evaluation: implement ADR 0006 as written in #45, or amend the ADR to allow synchronous scoring for knowledge strategies.
3. Whether the route-declaration rule needs an ADR.
4. How a platform administrator without an organization membership signs in (E2-06).
5. Branch protection and required checks on `main` (owner, GitHub administration).
6. OpenAPI contract: when to commit `apps/api/openapi.json` and turn on the drift gate.
7. The license is unset.

## 4. GitHub issue analysis

Closed issues: #2 (E2-03), #3 (E10-01), #4 (E10-02), #7 (E2-04), #10 (E2-05). Open issues: 54 (#12–#65), created 2026-12-19. #12–#64 map one-to-one to the open Phase 1 backlog items in `docs/product/PRODUCT_BACKLOG.md`; #65 is a dev-tooling bug. Phases 2–4 (E12–E14) have no issues, deliberately: Phase 2 is blocked by the execution security checklist.

All open issues are assigned to `coumarane`. The ten Wave 0 issues carry a `skillforge-assignment` block naming `claude-code` and session `c1259238-a3cd-4bbe-9eac-684bce3c39b7`. Another agent must not start them without the owner reassigning the block (`docs/agents/COLLABORATION.md`).

Priority and complexity are the backlog's values. The backlog uses P0–P2 and S/M/L; none are P3, XS or XL except #65, estimated XS.

Agent recommendation: under the operating model approved later on 2026-12-19 (`docs/agents/COLLABORATION.md`), Cursor implements and Claude Code reviews every issue; issues touching sessions, tokens, tenancy, audit, privacy or scoring also get the `security-audit` skill. The per-issue plan is `docs/project/PHASE1_IMPLEMENTATION_PLAN.md`.

| # | Title | Epic | Component | Pri | Cx | Depends on (open) | Blocks | Ready now | Key acceptance criteria (full list in the issue) | Current state in code | Implement → Review | Conflicts |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| #12 | platform administration and break-glass (E2-06) | E2 | identity | P0 | M | none open | — | Yes (block present) | Platform admin creates an organization. Submission read without break-glass is denied and audited. | Partial: `platform_administrators` table and the `platform.*` permissions exist; no platform routes, no break-glass, and a platform admin with no membership cannot sign in. | Cursor → Claude Code + security-audit | #16 settings permissions; T-20 in the threat model. |
| #13 | rate limits on login and invitation redemption (E2-07) | E2 | identity | P0 | S | none open | — | Yes (block present) | Excess attempts receive 429 and a problem body. | Missing: no rate limiting anywhere. | Cursor → Claude Code + security-audit | — |
| #14 | members, invite staff, suspend, revoke sessions (E3-01) | E3 | organizations | P0 | M | none open | #15, #17, #29, #55 | Yes (block present) | Suspended member's next request is unauthorized. Audit contains actor and target. | Missing: no member routes. `sessions` can be revoked; suspension does not exist yet. | Cursor → Claude Code + security-audit | #17 (organization suspend) reuses session revocation; #13 if login paths change. |
| #15 | teams (E3-02) | E3 | organizations | P1 | S | #14 | — | No | Team and members are organization-scoped. | Partial: `teams` and `team_members` tables exist; no API. | Cursor → Claude Code | — |
| #16 | retention setting, region, quota document (E3-03) | E3 | organizations | P0 | S | none open | #18, #53 | Yes (block present) | Default retention is 180 days. Values round-trip through the API. | Missing: no retention API; one retention reference in services. | Cursor → Claude Code | — |
| #17 | suspend organization (E3-04) | E3 | organizations | P0 | S | #14 | — | No | Suspended org rejects new sessions and new attempts. Audit remains readable to platform audit permission. | Missing. Shares session-revocation logic with #14. | Cursor → Claude Code + security-audit | — |
| #18 | branding fields stored, UI deferred (E3-05) | E3 | organizations | P2 | S | #16 | — | No | JSON fields validate and are unused by the Phase 1 candidate UI. | Missing; schema fields only planned. | Cursor → Claude Code | — |
| #19 | type registry and Pydantic config models for Phase 1 types (E4-01) | E4 | challenges | P0 | M | none open | #20, #21, #42 | Yes (block present) | Unknown `type` is rejected. Core attempt service has no `if type ==` chain. Adding a fixture type in a test does not require editing the attempt aggregate. | Partial and conflicting: `CHALLENGE_TYPES` exists in `logic.py`, but `services.create_challenge` branches on `type_key` (an `if type ==` chain), which this issue's criteria forbid. | Cursor → Claude Code | #20, #21, #42 edit the same challenge-type code: land #19 first. |
| #20 | draft single-choice, multiple-choice, true/false (E4-02) | E4 | challenges | P0 | L | #19 | #22, #23, #24 | No | Correct answers are omitted from any response serialized for `attempts.take`. | Partial: single-choice, multiple-choice and true/false drafts are created through the prototype `create_challenge`. The candidate projection hides keys (`logic.public_projection`). No draft-update API. | Cursor → Claude Code | — |
| #21 | free text and scenario with rubric criteria (E4-03) | E4 | challenges | P0 | M | #19 | #56 | No | Criteria weights persist on the version. Confidential author notes are not in the candidate DTO. | Partial: free text is accepted with `rubricMax`; `evaluation_criteria` is written. Scenario type and confidential author notes are not verified. | Cursor → Claude Code | — |
| #22 | categories, skills, tags, difficulty, duration, max score (E4-04) | E4 | challenges | P0 | M | #20 | — | No | Difficulty is one of the four SRS values. | Partial: `skills`, `tags` and their link tables exist; no API. | Cursor → Claude Code | — |
| #23 | review and publish; immutability trigger (E4-05) | E4 | challenges | P0 | M | #20 | #25, #26, #27, #32 | No | `UPDATE` of instruction body on a published row fails. A new version can be drafted from it. | Mostly present: publish route and the `challenge_versions_freeze` trigger exist and are tested. Review step missing. | Cursor → Claude Code | — |
| #24 | public and confidential assets in separate object prefixes (E4-06) | E4 | challenges | P0 | M | #20 | — | No | Candidate-scoped credentials, when introduced, cannot `GetObject` the confidential prefix. Phase 1 API never returns confidential keys to candidates. | Missing: MinIO runs in compose, but no code uses object storage. | Cursor → Claude Code | — |
| #25 | preview (E4-07) | E4 | challenges | P1 | S | #23 | — | No | Preview creates no attempt row. | Missing. | Cursor → Claude Code | — |
| #26 | duplicate (E4-08) | E4 | challenges | P1 | S | #23 | — | No | Duplicate is a draft. Published source is unchanged. | Missing. | Cursor → Claude Code | — |
| #27 | prerequisites recorded (E4-09) | E4 | challenges | P2 | S | #23 | — | No | Stored and returned to authors. Template assembly shows a warning. | Missing. | Cursor → Claude Code | — |
| #28 | candidate profile and job position (E5-01) | E5 | candidates, invitations | P0 | M | none open | #29, #31 | Yes (block present) | Profile is invisible to a second organization in the RLS test. | Partial: `candidates` and `job_positions` tables exist; candidates are created only by invitation. | Cursor → Claude Code | — |
| #29 | invitation token, mail, scoped session (E5-02) | E5 | candidates, invitations | P0 | L | #28, #14 | #30, #34, #54 | No | Raw token is not stored. Second redeem fails. Session cannot list other candidates. Mailpit receives the message in local compose. | Partial: hashed single-use tokens, redemption and the candidate session exist; a `notifications` row is written, but no mail is sent. | Cursor → Claude Code + security-audit | #13 (rate limits on redemption), #54 (mail templates). |
| #30 | batch invite with per-row results (E5-03) | E5 | candidates, invitations | P1 | M | #29 | — | No | One bad email does not erase successful rows. Each assignment id is distinct. | Missing. | Cursor → Claude Code | — |
| #31 | candidate status transitions (E5-04) | E5 | candidates, invitations | P0 | S | #28 | — | No | Illegal transitions return 409. Withdrawn candidate cannot start a new attempt. | Partial: `assignments.status` moves invited → submitted; no transition rules or API. | Cursor → Claude Code | — |
| #32 | assessment template (E6-01) | E6 | assessments | P0 | M | #23 | #33 | No | Only published versions attach. Weights must be > 0. | Missing as a reusable template: `create_event_with_item` builds an assessment with one item inline. | Cursor → Claude Code | — |
| #33 | event window, async and live mode flag (E6-02) | E6 | assessments | P0 | M | #32 | #34, #39, #57 | No | Start outside the window is rejected. `live` does not enable observation in Phase 1; it records the mode. | Partial: event window exists; no live/async mode flag, and creation is single-item only. | Cursor → Claude Code | — |
| #34 | assignment per candidate (E6-03) | E6 | assessments | P0 | M | #33, #29 | #35 | No | One candidate cannot open another assignment id. | Partial: an assignment is created per invitation. | Cursor → Claude Code | — |
| #35 | attempt snapshot, autosave, version conflict (E6-04) | E6 | assessments | P0 | L | #34 | #36, #37, #40, #41 | No | Snapshot stores version ids, weights, criteria, duration, and content hashes. Reload returns the last acknowledged draft. Stale version returns 409. | Mostly present: snapshot freeze trigger, `save_draft` with `draftVersion` conflict. | Cursor → Claude Code | — |
| #36 | server deadline and accommodation (E6-05) | E6 | assessments | P0 | M | #35 | #38 | No | Deadline equals start plus duration plus accommodation. Client-supplied deadline is ignored. | Mostly present: server deadline and `accommodation_seconds`; late-submit test exists. | Cursor → Claude Code | — |
| #37 | confirm submit and idempotency (E6-06) | E6 | assessments | P0 | M | #35 | #43, #44, #52, #58 | No | Double submit with the same idempotency key returns the original result. Submit after deadline returns 409 and moves an open attempt to `expired`. | Partial: submit exists; the web sends `idempotency-key`, but the server ignores it and the `idempotency_keys` table is unused. The confirm dialog exists in the UI. | Cursor → Claude Code + security-audit | #45 changes what submit returns (async score). |
| #38 | expiry sweep (E6-07) | E6 | assessments | P0 | S | #36 | — | No | A due attempt that was not submitted becomes `expired` exactly once. | Missing: no sweep job. | Cursor → Claude Code | — |
| #39 | cancel and reschedule (E6-08) | E6 | assessments | P1 | S | #33 | — | No | Cancel does not delete submitted attempts. | Missing. | Cursor → Claude Code | — |
| #40 | show tools and documentation policy (E6-09) | E6 | assessments | P1 | S | #35 | — | No | Policy text is frozen in the snapshot. | Missing. | Cursor → Claude Code | — |
| #41 | randomize item order at start (E6-10) | E6 | assessments | P1 | S | #35 | — | No | Two attempts can differ in order. Each snapshot's order is stable across reload. | Missing: no randomization. | Cursor → Claude Code | — |
| #42 | strategy interface, registry, timeout, evidence row (E7-01) | E7 | evaluation | P0 | M | #19 | #43, #44 | No | A strategy that exceeds its timeout is stored as `timed_out` and does not leave the attempt in `evaluating`. | Missing as specified: scoring is direct function calls (`score_exact`, `score_multi`); no registry, timeout or evidence row per ADR 0010. | Cursor → Claude Code | — |
| #43 | exact match and multiple-answer strategies (E7-02) | E7 | evaluation | P0 | M | #42, #37 | #45, #46 | No | All-or-nothing and proportional modes match the criterion config. Score is computed on the server. | Mostly present: `score_exact` and `score_multi` with tests; to be moved behind #42's registry. | Cursor → Claude Code | — |
| #44 | manual rubric (E7-03) | E7 | evaluation | P0 | M | #42, #37 | #46, #59 | No | Reviewer id is stored. Previous manual row is retained. Official score is the latest submitted manual score. | Mostly present: `add_manual_review` and the publish gate test; rubric completeness rules to be checked. | Cursor → Claude Code | — |
| #45 | outbox handoff from submit to evaluation (E7-04) | E7 | evaluation | P0 | M | #43 | — | No | Killing the worker after commit still results in an evaluation once the worker returns. | Deviation: submit evaluates synchronously and writes the outbox row as already published; the Celery task exists but is never enqueued (ADR 0006). | Cursor → Claude Code + security-audit | #37 (idempotent submit) and #43/#44 touch submit/evaluate. |
| #46 | attempt total from weights (E7-05) | E7 | evaluation | P0 | S | #43, #44 | #47 | No | Total equals the sum of official criterion scores. Unscored manual criteria leave the total incomplete, not zeroed silently, until the report rules in E8 apply. | Partial: `recompute_scores` exists. | Cursor → Claude Code | — |
| #47 | report draft, publish gate, candidate view (E8-01) | E8 | reporting | P0 | M | #46 | #48, #49, #50, #52, #54, #59 | No | Publish returns 409 while a mandatory manual criterion is unscored. Candidate sees only their published report. Report text states a person decides employment outcomes. | Mostly present: report publish/read and the candidate scope check exist; the draft state is to be confirmed. | Cursor → Claude Code | — |
| #48 | skill grouping table (E8-02) | E8 | reporting | P1 | S | #47 | — | No | Criteria with skills group in the report. No composite rank is displayed. | Missing. | Cursor → Claude Code | — |
| #49 | CSV export (E8-03) | E8 | reporting | P0 | S | #47 | — | No | CSV columns match the published figures. No solution column exists. | Missing: no CSV. | Cursor → Claude Code | — |
| #50 | template completion counts (E8-04) | E8 | reporting | P1 | S | #47 | — | No | Counts include submitted, expired, and cancelled. No automatic shortlist. | Missing. | Cursor → Claude Code | — |
| #51 | append-only audit, hash chain columns (E9-01) | E9 | audit, administration | P0 | M | none open | #60 | Yes (block present) | Application role has no `UPDATE` or `DELETE` on `audit_events`. A tampered hash fails a verifier test. | Mostly present: `audit_events` has `prev_hash`/`event_hash`, UPDATE and DELETE are revoked from the app role. Missing: a chain verification check and a read API beyond `GET /audit-events` (last 100). | Cursor → Claude Code + security-audit | — |
| #52 | candidate export (E9-02) | E9 | audit, administration | P0 | M | #37, #47 | #53, #60 | No | Export JSON contains profile, submissions, and published scores for that candidate only. Action is audited. | Partial: `export_candidate` exists (JSON); scope check present. | Cursor → Claude Code + security-audit | — |
| #53 | deletion and anonymization job (E9-03) | E9 | audit, administration | P0 | L | #16, #52 | — | No | Second run is a no-op. Legal hold skips the candidate. Email search no longer finds them. Audit event has no email. | Partial: `erase_candidate` runs synchronously and writes `erasure_events`; no job and no retention driver. | Cursor → Claude Code + security-audit | #16 retention drives it; #52 export. |
| #54 | invitation and report mail templates (E9-04) | E9 | audit, administration | P0 | S | #29, #47 | — | No | Templates include organization name. Local sink is Mailpit. | Missing: no templates, no mail sending. | Cursor → Claude Code | — |
| #55 | organization member screens (E10-03) | E10 | web | P0 | M | #14 | — | No | Browser flow covers invite and suspend. | Missing: the Members page is a placeholder (#4). | Cursor → Claude Code | — |
| #56 | challenge editor for Phase 1 types (E10-04) | E10 | web | P0 | L | #21 | — | No | Author can draft and publish a single-choice item in the browser. Preview does not show the answer key in the candidate frame. | Missing: the placeholder page plus the admin-only quick-assessment form on the overview. | Cursor → Claude Code | — |
| #57 | template and event screens (E10-05) | E10 | web | P0 | M | #33 | — | No | Recruiter can build a two-item template and open a window. | Missing: placeholder. | Cursor → Claude Code | — |
| #58 | candidate examination shell (E10-06) | E10 | web | P0 | L | #37 | #61, #62 | No | Refresh keeps drafts and the server deadline. Submit requires confirmation. Expired attempt cannot submit. Verified in a browser. | Partial: prototype `app/exam/invite/page.tsx` (redeem, answer, confirm submit, result). | Cursor → Claude Code | #37 and #36 define the server contract the shell uses. |
| #59 | rubric scoring and report screens (E10-07) | E10 | web | P0 | M | #44, #47 | #62 | No | Interviewer scores free text. Publish stays disabled until the rubric is complete. | Missing: the Reports page is a placeholder; report publish by attempt id on the overview. | Cursor → Claude Code | — |
| #60 | audit and export screens (E10-08) | E10 | web | P1 | M | #51, #52 | — | No | Auditor does not receive a control that fetches submission bodies. | Missing: the Audit log page is a placeholder. | Cursor → Claude Code | — |
| #61 | authorization matrix tests for every P0 permission (E11-01) | E11 | hardening | P0 | L | #58 | — | No | CI fails if a new route omits an authorization test. | Partial and overlapping: #10 (PR #11) added a route inventory test and a per-role matrix for all current routes. Rescope to the routes added later and to the E10-06 dependency. | Cursor → Claude Code + security-audit | Overlaps the matrix merged in PR #11. |
| #62 | playwright path: invite, take, score, publish (E11-02) | E11 | hardening | P0 | L | #58, #59 | — | No | The test uses a disposable Keycloak user and a Mailpit link. It is not a screenshot-only check. | Missing: no committed Playwright suite; local scratch scripts only. | Cursor → Claude Code | — |
| #63 | dependency and secret scanning in CI (E11-03) | E11 | hardening | P0 | S | none open | — | Yes (block present) | The workflow runs on pull requests. Documented exceptions have an expiry. | Mostly present: CI runs Gitleaks (worktree + history), pip-audit and npm audit on pull requests; the Gitleaks exception has an owner and review date. Likely only verification and a docs check remain; candidate for closure after verification. | Cursor → Claude Code | May be largely complete already. |
| #64 | backup and restore drill on local volumes, documented (E11-04) | E11 | hardening | P1 | S | none open | — | Yes (block present) | A written drill log shows a restored attempt row. This does not claim a production RPO has been met. | Missing. | Cursor → Claude Code | — |
| #65 | environment cleanup fails when Node leaves files in its temp directory | dev tooling | dev tooling | P1 | XS | none open | — | Yes (block present) | Cleanup removes its own temp directory, including Node files; never another project's. | Bug: `environment.py cleanup` fails on `node-compile-cache` (see the issue). | Cursor → Claude Code | — |

### 4.1 Duplicate, obsolete, partial or mis-scoped issues

| Issue | Finding | Suggested action (owner decides) |
| --- | --- | --- |
| #61 E11-01 authorization matrix | Largely delivered by #10 / PR #11 for every current route. | Rescope to "keep the matrix complete as routes are added" or close after #58. |
| #63 E11-03 dependency and secret scanning | CI already runs Gitleaks, pip-audit and npm audit on pull requests; the exception has a review date. | Verify against its criteria and close, or narrow to the missing piece. |
| #23 E4-05, #35 E6-04, #36 E6-05, #43 E7-02, #44 E7-03, #47 E8-01, #51 E9-01 | Mostly present as prototype code with tests. | Treat as "verify against acceptance criteria, then fill gaps", not greenfield. Complexity may be lower than estimated. |
| #19 E4-01 vs #20, #21, #42 | Same code region; #19's criterion (no `if type ==` chain) conflicts with the current `create_challenge`. | Land #19 first; others rebase on it. |
| #45 E7-04 | Requires reversing the synchronous evaluation path, which changes what submit returns to the exam page (#58). | Agree the response contract (score now vs pending) before #37 and #58. |
| #14 E3-01 and #17 E3-04 | Both need session revocation on suspension. | Implement the revocation primitive once in #14. |
| #29 E5-02 and #54 E9-04 | Both involve sending mail. | #29 sends the invitation; #54 owns templates. Agree the notification interface in #29. |
| #18 E3-05 (P2), #27 E4-09 (P2) | Low priority. | Can be deferred without blocking Phase 1 exit. |

No issue is an exact duplicate.

## 5. Dependency and execution plan

The pasted prompt ended at "Wave 0"; the waves below follow from the dependency graph. A wave can start when every dependency in earlier waves is merged. Within a wave, issues are independent unless the conflicts column says otherwise.

| Wave | Issues | Notes |
| --- | --- | --- |
| 0 | #65, #12, #13, #14, #16, #19, #28, #51, #63, #64 | All have assignment blocks. Start with #65 (XS), then #14, #19, #28 (they unblock the most). |
| 1 | #15, #17, #18, #20, #21, #29, #31, #42, #55 | #55 (member screens) needs #14. #29 needs #14 and #28. |
| 2 | #22, #23, #24, #30, #56 | |
| 3 | #25, #26, #27, #32 | |
| 4 | #33 | |
| 5 | #34, #39, #57 | |
| 6 | #35 | |
| 7 | #36, #37, #40, #41 | |
| 8 | #38, #43, #44, #58 | |
| 9 | #45, #46, #61 | |
| 10 | #47 | |
| 11 | #48, #49, #50, #52, #54, #59 | |
| 12 | #53, #60, #62 | #62 (Playwright path) closes the Phase 1 loop. |

Critical path to the Phase 1 browser path (#62), 13 issues long:
#19 → #20 → #23 → #32 → #33 → #34 (also needs #29 ← #14, #28) → #35 → #37 → #43 / #44 → #46 → #47 → #59 → #62.

```mermaid
flowchart LR
  i19["19: types"] --> i20["20: choice drafts"] --> i23["23: publish"] --> i32["32: template"] --> i33["33: event"] --> i34["34: assignment"]
  i14["14: members"] --> i29["29: invitation"]
  i28["28: candidate"] --> i29 --> i34
  i34 --> i35["35: attempt"] --> i37["37: submit"] --> i43["43: exact"] --> i46["46: total"]
  i19 --> i42["42: strategies"] --> i43
  i42 --> i44["44: rubric"] --> i46 --> i47["47: report"] --> i59["59: report UI"] --> i62["62: Playwright"]
  i37 --> i58["58: exam shell"] --> i62
  i14 --> i55["55: member UI"]
  i21["21: rubric items"] --> i56["56: editor"]
  i33 --> i57["57: event UI"]
  i47 --> i52["52: export"] --> i53["53: deletion"]
  i16["16: retention"] --> i53
  i51["51: audit"] --> i60["60: audit UI"]
  i52 --> i60
```

Parallelism: Wave 0 has ten independent issues, so Cursor sessions could work in parallel if the owner assigns them separate sessions (one active owner per issue; worktree reservations prevent duplicate worktrees on one machine). Avoid running #19 in parallel with #20, #21 or #42.

## 6. How another agent continues

1. Read `AGENTS.md`, `docs/agents/COLLABORATION.md` and `docs/agents/WORKFLOW.md`.
2. Pick an issue whose assignment block names you (the owner writes it), whose dependencies are merged, and whose worktree is not reserved.
3. Create the worktree `../skillforge-worktrees/<type>-<issue>-<slug>` on branch `<type>/<issue>-<slug>` from `main`.
4. Install with `uv sync --locked` (`apps/api`) and `npm ci` (`apps/web`). For a running stack: `SKILLFORGE_DEV_MINIO_IMAGE=minio/minio@sha256:a1ea29fa28355559ef137d71fc570e508a214ec84ff8083e39bc5428980b015e python3 scripts/dev/environment.py start`, then `serve`; `accounts` prints that environment's demo password.
5. Run the gates in `docs/agents/TOOLING.md`. UI changes need a browser pass. Update the docs that describe the changed behavior in the same change.
6. Open a PR with the template filled with real evidence. Humans merge. After merge: stop `serve`, run `environment.py cleanup`, remove the worktree, delete the branch.

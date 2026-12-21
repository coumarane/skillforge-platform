# SkillForge Phase 1 completion and independent review

This report was first written on 2026-12-20 after the Claude Code takeover (PR #231) It was updated twice on 2026-12-21: first after the remaining Phase 1 work merged, then after the final hardening of #246–#248 and the release-candidate regression. Both updates were made under the sole-agent model ([SOLE_AGENT_MODE_2026-12-20.md](../agents/SOLE_AGENT_MODE_2026-12-20.md)). GitHub Issues remain authoritative. A closed issue is not evidence of production readiness, and this report does not claim it.

| | |
| --- | --- |
| Author | claude-code, session `6f1c19c5-feab-4766-b034-45f295d3f765` |
| Operator | coumarane |
| `main` at takeover | `b650b3e25227e9fd74afc85a7835dac5dc730a3b` |
| `main` at first report | `a5f2a3b` (PR #231) |
| `main` validated for the first update | `a90bcdffd17df9f9e9c6cad6647d1d9cbc6bf738` (PR #249) |
| `main` validated for this update | `2d4b0a2` (PR #256); the `v0.1.0-rc.1` tag is on the commit that merges this report, which changes documentation only |
| Open issues | #257 (this release record) until it merges |
| Untrusted code execution | Off. The `SECURITY_ARCHITECTURE.md` checklist has not been run or signed. |

## 1. Takeover

Before taking any of the three open Cursor issues, Claude Code checked that Cursor had stopped:

- Cursor's worktrees for #223, #12 and #53 were clean and pushed.
- The `cursor-agent` process was idle.
- No file in those worktrees had changed in the previous six hours.

The previous reservation records were preserved, the reservation sessions were replaced, and the assignments were reassigned with `scripts/worktrees/assign.py --replace`. Each issue body keeps the earlier Cursor block in its history block. Cursor's commits were never rewritten. Claude Code changes are added as new commits that carry the `Agent: claude-code` trailers, and every squash body has those trailers so attribution survives the merge.

| Issue | Previous Cursor session |
| --- | --- |
| #223 | `57590b6e-0cbb-44fa-a351-22901b498bc0` |
| #12 | `789a17fd-20d2-4127-a568-9e14427c2174` |
| #53 | `08fd4d7b-3653-4a9a-ad52-a8f70b65a64c` |

## 2. Implementation summary

### 2.1 Cursor (2026-12-18 to 2026-12-19)

Cursor merged 103 pull requests in its overnight and temporary autonomous mode. Each one is listed, with its squash SHA and session, in [the overnight report](OVERNIGHT_CURSOR_2026-12-19.md). Claude Code checked every row of that report against GitHub with a script: pull request state, squash SHA and session all matched. Claude Code then completed that report through PR #224 (squash `189a546`). The feature areas are summarized in [PROJECT_STATUS.md](../project/PROJECT_STATUS.md).

Cursor left two pull requests unmerged:

- **#99**, for issue #12: platform administration and break-glass.
- **#146**, for issue #53: asynchronous deletion and retention.

### 2.2 Claude Code (2026-12-20)

| Item | Result | Reference |
| --- | --- | --- |
| #223 overnight report | Verified against GitHub, completed, merged | PR #224, `189a546` |
| #12 platform administration and break-glass | Reviewed. Five defects fixed (section 3.1). Pushed. **Not merged.** | PR #99, merge commit `d014b85` |
| #53 deletion and anonymization | Reviewed. Eight defects fixed (section 3.2). Pushed. **Not merged.** | PR #146, merge commit `9814c46` |
| #225 scoring screen showed raw Markdown | Fixed. The Phase 1 browser-exit Playwright test was also failing on `main` and is repaired. | PR #227, `ccb8758` |
| #228 no structured logs (E2-01, P0) | Fixed: JSON logs, request access line, outbox failure warnings; uvicorn's query-string access log removed | PR #229, `a519eee` |
| #226 outbox retry without backoff; mail never dead-letters | Filed; implemented later (section 2.3) | issue #226 |
| #230 this report | Merged | PR #231, `a5f2a3b` |

Claude Code's own work, PRs #227, #229 and the fix commits in #99 and #146, was **self-reviewed only**.

### 2.3 Claude Code, sole-agent mode (2026-12-20 to 2026-12-21)

On 2026-12-20 the owner made Claude Code the sole engineering agent, with merge authority after self-review, and waived the independent coding-agent review for this cycle. Everything below was **self-reviewed only**. It was not independently reviewed.

| Item | Result | Reference |
| --- | --- | --- |
| #53 deletion and anonymization | Second review pass before merge. Fixed: a dead-lettered job could not be restarted; the retention sweep was active by default; duplicate `erasure_events` broke the unique index on upgrade; deletion wrote no logs. Merged. | PR #146, `0c5ce8c` |
| #12 platform administration and break-glass | Second review pass before merge. Migration renumbered to `0022`. Fixed: no early-revoke route; a revoked grant could be reinstated; break-glass access was missing from the tenant's own audit trail. Merged. | PR #99, `784c258` |
| #233 sole-agent operating model | AGENTS.md and the collaboration docs updated; Cursor and Codex configuration kept, no work assigned | PR #237, `e979a8b` |
| #226 outbox retry | One retry policy for evaluation, invitation mail, report mail and deletion: 8 attempts, exponential backoff from 30 s capped at 1 h with jitter, then dead-letter. Undeliverable invitations drop the token cipher. Migration `0023`. | PR #238, `20c05b4` |
| #234 accessibility and responsive layout | axe-core (WCAG 2.1 A/AA) and overflow checks at 375, 768 and 1440 px on 17 screens. Fixed a label-in-name mismatch on the organization switcher and an 86 px overflow of the exam header on mobile. | PR #239, `811c1a1` |
| #232 per-organization retention | Owner decision 2026-12-20: automatic deletion off by default, no default period. Migration `0024`; activation needs a period in the same request and is audited; the global switch is removed; invitation mail states a period only when deletion is active. | PR #240, `23ca946` |
| #235 performance baseline | `scripts/dev/perf_baseline.py`; results in [PERFORMANCE_BASELINE.md](../operations/PERFORMANCE_BASELINE.md) | PR #241, `0db663a` |
| #242 deletion had no screen | Found while writing the UAT checklist. Delete action with confirmation on the Candidates screen. | PR #243, `2299763` |
| #236 UAT environment and checklist | `scripts/dev/uat.py` and [UAT_ACCEPTANCE_CHECKLIST.md](../operations/UAT_ACCEPTANCE_CHECKLIST.md) | PR #244, `a97ac3b` |
| #245 platform MFA setting | Startup refuses an empty `PLATFORM_ADMIN_MFA_AMR` and single-factor values | PR #249, `a90bcdf` |
| Follow-ups filed | #246, #247 and #248; fixed in the final hardening (section 2.4) | issues |

**Correction.** The first version of this report said in section 3.2, row 6, that retention was "off by default". That was wrong when written: `organizations.retention_days` defaulted to 180 and the sweep ran. #146 added an off-by-default global switch before merging, and #240 replaced it with per-organization activation, which is off by default with no default period.

### 2.4 Final hardening and release candidate (2026-12-21)

On 2026-12-21 the owner instructed that #246, #247 and #248 be fixed before the release candidate is tagged. All three were **self-reviewed only**.

| Item | Result | Reference |
| --- | --- | --- |
| #246 platform administrator session limits | Platform access lapses after 60 minutes from sign-in, or after 15 minutes idle, and the lapse is audited as `auth.platform_access_ended`. Creating or suspending an organization and opening break-glass require a sign-in at most 5 minutes old; re-authentication sends `prompt=login` and `max_age=0` and checks `auth_time`. Break-glass grants last at most 30 minutes. All four values are configurable and validated at startup. Migration `0025`. Verified against the local Keycloak. | PR #254, `8d10c42` |
| #247 erasure by immutable id | The residue function now takes only the candidate id. It locks the candidate and requires `deletion_pending` in the current organization. It never erases an address that another live candidate uses. Notifications carry a tenant-scoped `candidate_id` with a composite foreign key. Stale, held, missing and already-deleted requests are skipped, and stale ones are audited. Tests cover duplicate emails, email changes, cross-tenant candidates, concurrent deletion and stale references. Migration `0026`; its downgrade is refused because it is irreversible. | PR #255, `1f81d68` |
| #248 erasure reconciliation after a restore | Erasures are also written to a ledger database outside the backup boundary. It holds only the organization id, the subject id and timestamps ([ADR 0015](../adr/0015-erasure-ledger-outside-the-restore-boundary.md)). When the ledger records erasures that the application database lacks, the API returns 503 and the worker runs no task (fail closed), until `skillforge erasures reconcile` re-applies them. A six-step integration test runs a real `pg_dump` and `pg_restore`. Migration `0027`. [DISASTER_RECOVERY.md](../operations/DISASTER_RECOVERY.md) is updated. | PR #256, `2d4b0a2` |
| Versioning | The untagged Phase 0 changelog entry is renamed from 0.1.0 to 0.0.1; Phase 1 is 0.1.0-rc.1 | #257 |

## 3. Independent review findings

Claude Code reviewed work it did not write, Cursor's, so these findings are independent review. They are not a security audit by a third party.

### 3.1 PR #99, platform administration and break-glass (#12)

| # | Severity | Defect | Fix |
| --- | --- | --- | --- |
| 1 | High | The issue required MFA for platform administrators. It was not enforced: any password-only session held platform permissions. | The ID token `amr` must intersect `PLATFORM_ADMIN_MFA_AMR`. The session records `mfa`, and `load_principal` drops platform permissions without it. A platform admin without MFA and with no organization is refused with `mfa_required`, and the refusal is audited. The local Keycloak realm gives the platform user OTP and an AMR mapper. |
| 2 | High | The migration number collided with `main` (`0008`). | Renumbered to `0021_break_glass` on top of `0020_follow_up_notes`. |
| 3 | High | A grant could be extended or lengthened by `UPDATE`. | CHECK constraints: reason 8–500 characters, expiry within 60 minutes of creation. Only `revoked_at` can be updated. The expiry comes from the database clock. |
| 4 | Medium | A second suspend route duplicated #17's route. | Removed; #17's route stays. |
| 5 | Medium | The branch was far behind `main`. | Merged `main` without rewriting history. |

Validation of `d014b85`, run locally:

| Check | Result |
| --- | --- |
| Unit tests | 86 passed |
| Integration tests | 202 passed |
| `scripts/tests` | 44 passed |
| Web typecheck, tests, build | pass (214 tests) |
| ruff, mypy, Gitleaks, doc links | pass |
| `smoke-isolation.py --servers`, two real Keycloak stacks | pass |

On a real stack, the platform user's password alone stopped at the OTP form, a wrong code was refused, and the right code granted platform permissions. CI on the PR passed: `api`, `web` and `quality`.

### 3.2 PR #146, deletion and anonymization (#53)

| # | Severity | Defect | Fix |
| --- | --- | --- | --- |
| 1 | High | The migration number collided with `main` (`0020`). | Renumbered to `0021_candidate_deletion`. |
| 2 | High | A legal hold placed after the request left the job unpublished forever, and it kept occupying the 50-row batch. | The candidate's previous status is restored, `candidate.deletion_skipped {reason: legal_hold}` is audited, and the job is closed. |
| 3 | High | Personal data survived deletion: notifications, outbox mail payloads, manual review comments, report snapshot comments, follow-up notes and idempotency responses. | All of these are scrubbed. A SECURITY DEFINER residue function refuses to run unless the candidate is `deleted` in the current organization. A test searches every public table, as text, for the email address and the name. |
| 4 | Medium | No retry backoff; a failure was retried on every tick. | `outbox_messages.available_at`: 30 s, doubling, capped at 1 h. Dead-letter after 8 attempts. |
| 5 | Medium | The request was not audited with its actor. | `candidate.deletion_requested {source}`, with the requesting user, or no actor for retention. |
| 6 | Medium | Retention invented a period by falling back to `created_at` for candidates who were never assigned. | Retention applies only to assigned candidates. (The original text here said retention was off by default; it was not. See the correction in section 2.3.) |
| 7 | Medium | A pending or deleted candidate could redeem an unused invitation. This defect is also on `main`. | Redemption returns 404 for these candidates. |
| 8 | Medium | No protection against concurrent workers. | `FOR UPDATE` on the candidate row. The erasure event uses `ON CONFLICT DO NOTHING`, and the audit entry is written only when that insert succeeds. |

Validation of `9814c46`, run locally:

| Check | Result |
| --- | --- |
| Unit tests | exit 0 |
| Integration tests | 197 passed |
| `scripts/tests` | 44 passed |
| ruff, mypy, Gitleaks, doc links | pass |

All runs used synthetic data in disposable containers. CI passed: `api`, `web` and `quality`.

### 3.3 Retrospective review of merged Cursor work

The review was targeted at the priority areas the owner named. It did not read every line of the 103 pull requests.

| Area | Checked | Finding |
| --- | --- | --- |
| Route authorization | A script listed every FastAPI route whose signature has no access dependency | Only health, readiness, sign-in, sign-out and `/me` routes, which are public or session-only by design. No gap. |
| CSRF | Middleware | Every mutating request except the exempt list needs a session-bound token. No gap. |
| Tenant isolation | RLS on every table with `organization_id`; SECURITY DEFINER functions | An existing test asserts enabled and forced RLS, with `sessions` as the only documented exception. Worker lookup functions are global by design and return ids only. No gap. |
| Idempotency | `idempotency.py`, policy 0004 | Keys are scoped by organization and RLS-scoped to the user. A collision between users returns 409 and leaks nothing. No defect. |
| Candidate projection | `candidate_view`, challenge type registry | Criteria are removed; a run-time guard refuses any projection containing `correctOptionIds`. No gap. |
| Invitation tokens | `notifications/crypto.py`, dispatch | Stored hashed. The outbox holds a Fernet ciphertext, discarded after sending. The key is derived from the session secret: debt (section 7). |
| Outbox consumers | evaluation, invitation mail, report mail | **Defect #226**: no backoff, and mail never dead-letters. |
| Logging | Whole package | **Defect #228**: no logging at all, although E2-01 is P0. Fixed in #229. |
| Frontend | Scoring screen | **Defect #225**: raw Markdown. Fixed in #227. |
| Browser exit test | `invite-take-score-publish.spec.ts` | **Defect**: failing on `main`, because later help text made the locator ambiguous. Fixed in #227. |
| Deletion and privacy | Whole PR #146 | Section 3.2. |
| Platform administration | Whole PR #99 | Section 3.1. |

## 4. Completed and remaining issues

- Closed issues: 127. Merged pull requests: 129. Both counts are from 2026-12-21, before this update.
- Every Phase 1 issue is closed, including the follow-ups #246, #247 and #248. The only open issue is #257, this release record.

## 5. Spec coverage

`specs/` holds 001–014, and all are merged on `main`. Specs 006 and 014 were updated for per-organization retention (#240). No spec overrides the SRS or an ADR.

## 6. Test results on `2d4b0a2` (2026-12-21, actual runs)

These are the release-candidate regression results. The earlier run on `a90bcdf` had 103 unit tests, 225 integration tests and 218 Vitest tests, with all other rows the same.

| Suite | Result |
| --- | --- |
| API unit (includes the Alembic graph test: single head `0027_erasure_reconciliation`) | 107 passed |
| API integration, Testcontainers PostgreSQL 17 | 273 passed |
| `scripts/tests` | 45 passed |
| ruff format and check, mypy | pass |
| Web typecheck, Vitest, production build | pass; 31 files, 220 tests |
| Playwright on an isolated Compose stack with real Keycloak and Mailpit | 5 passed: invite, take, score and publish; candidate deletion; retention activation; axe and layout on sign-in and 12 staff screens; the journey also checks the exam shell, both report states and the scoring screen |
| Accessibility (axe-core, WCAG 2.1 A/AA) | 0 violations of any impact on 17 screens |
| Responsive layout at 375, 768 and 1440 px | 0 px horizontal overflow on 17 screens |
| Backup and restore drill | pass; restored attempt `01a2991d-…`; `productionRpoClaimed: false` |
| Audit chain verification (CLI, after the journey and the drill) | verified for both organizations and the platform chain; 37 events, 0 failures; database at `0027_erasure_reconciliation` |
| Two-stack isolation smoke with real Keycloak, platform OTP and platform re-authentication | pass. A first run timed out (45 s) fetching the web page, while a third stack and Playwright ran at the same time; the OIDC checks had passed. Rerun alone: pass. |
| Gitleaks, working tree and full history | pass |
| `pip-audit` | no known vulnerabilities |
| `npm audit` | 0 vulnerabilities |
| shellcheck, actionlint, zizmor, doc links | pass |
| CI `api`, `web`, `quality` | pass on every merged PR listed in sections 2.3 and 2.4 |

The machine slept during two earlier Playwright runs, and those runs failed. Both times the failures matched the sleep windows in `pmset` (for example 02:34:10 to 02:41:12 local time). The results above come from a run under `caffeinate -s`, with no sleep.

Performance baseline (on `811c1a1`, from [PERFORMANCE_BASELINE.md](../operations/PERFORMANCE_BASELINE.md)): read p95 between 13 and 18 ms, against the 300 ms NFR-PERF-001 target. It used a single sequential client and is not a capacity claim.

Not run:

- the owner's browser walkthrough ([UAT_ACCEPTANCE_CHECKLIST.md](../operations/UAT_ACCEPTANCE_CHECKLIST.md)), which is a Phase 1 exit criterion;
- a manual keyboard and screen-reader pass (axe covers only part of WCAG);
- any load test, or any test on production-like hardware.

## 7. Security assessment

The checks listed below are author self-review and automated tests. No third-party review or penetration test has been done.

**Holds on `main`:**

- forced RLS with a non-bypass application role;
- cross-tenant 404;
- hashed session ids and invitation tokens;
- CSRF on every mutation;
- an answer-key guard on the candidate projection;
- immutable published versions;
- a tamper-evident audit chain that verifies;
- no candidate-controlled scoring;
- execution off;
- platform permissions require a second factor, and startup refuses a single-factor AMR setting;
- platform access has a 60-minute maximum and a 15-minute idle timeout; sensitive platform operations need a sign-in at most 5 minutes old;
- break-glass grants are time-bounded, revocable once and audited in both the platform chain and the tenant chain;
- deletion erases personal data from every table, works from the candidate's immutable id, and is skipped under legal hold;
- after a backup restore, the API and worker stay closed until erasures recorded outside the restore boundary are re-applied;
- no automatic deletion unless an organization activates it;
- bounded outbox retries with dead-lettering;
- structured logs without tokens or bodies;
- secret and dependency scans clean.

**Weak or open:**

- The erasure ledger is only as safe as its separation. In production it needs its own PostgreSQL instance, credentials and backups. Locally it shares the Postgres container.
- Platform re-authentication was verified only against the local Keycloak.
- The mail encryption key is derived from `SKILLFORGE_SESSION_SECRET` unless `SKILLFORGE_MAIL_KEY` is set (debt).
- Traces and metrics are not implemented.

## 8. Architectural compliance

- **Modular monolith, shared schema with forced RLS, server-authoritative time, immutable published versions:** yes.
- **Advisory-only AI:** no AI evaluator exists.
- **Schema changes only through Alembic:** yes; migrations 0001–0027 with a single head, which `tests/test_migration_graph.py` checks.
- **No CTFd; no Kubernetes namespace treated as isolation:** yes.
- **Execution:** off.
- **Structured JSON logs:** yes, since #229.

## 9. Technical debt and known limitations

- The erasure ledger runs as a separate database in the same local container. Production separation is a deployment task.
- One secret serves both session signing and mail encryption by default.
- No OpenTelemetry traces, no Prometheus metrics, no alerting.
- Organization lifecycle and break-glass have API routes but no screens in Phase 1.
- Playwright is not a required CI check. It runs against a local isolated stack.
- `alembic/` is outside the lint scope.
- Celery and uvicorn log lines drop their arguments by design, so task names are not shown.

## 10. Deployment readiness

| Level | Assessment | Evidence |
| --- | --- | --- |
| Feature completeness (Phase 1 scope) | **Complete in code.** Every Phase 1 issue and follow-up is merged and tested. Release candidate `v0.1.0-rc.1`. | Sections 2 and 6 |
| Development | **Ready.** Per-worktree isolated stacks, real Keycloak, migrations, seeded data, green CI. | Section 6 |
| UAT | **Ready for the owner's walkthrough.** `scripts/dev/uat.py` gives a synthetic environment and the checklist has 30 steps. Not accepted until the owner signs it off. | UAT checklist |
| Production | **Not ready.** No production environment, no traces or metrics, no alerting, no measured RPO or RTO, no external security review, and an unset license. | Sections 7 and 9 |

## 11. Outstanding human approvals

1. The owner's browser walkthrough and sign-off of the Phase 1 exit ([UAT_ACCEPTANCE_CHECKLIST.md](../operations/UAT_ACCEPTANCE_CHECKLIST.md)).
2. The retention period for any organization that activates automatic deletion. This is a controller decision; the product has no default.
3. Whether the default platform session limits from #246 (60, 15, 5 and 30 minutes) suit production.
4. Repository visibility, waiting for the owner's plan decision.
5. License: unset.
6. Before any execution is enabled, the `SECURITY_ARCHITECTURE.md` checklist (Phase 2 entry gate).

## 12. Next milestone

1. The owner walks the UAT checklist on the `scripts/dev/uat.py` environment started from `v0.1.0-rc.1`. The tag is a release candidate, not a production release.
2. Once the owner accepts, record the Phase 1 exit in [PROJECT_STATUS.md](../project/PROJECT_STATUS.md) and cut `v0.1.0`. Defects found in UAT go into issues and a later `rc.N`.
4. Phase 2 (practical execution) starts only after the owner accepts the security checklist.

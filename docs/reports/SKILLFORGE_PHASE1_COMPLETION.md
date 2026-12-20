# SkillForge Phase 1 completion and independent review

This is a status snapshot taken on 2026-12-20 after the Claude Code takeover. GitHub Issues remain authoritative. A closed issue is not evidence of production readiness, and this report does not claim it.

| | |
| --- | --- |
| Author | claude-code, session `6f1c19c5-feab-4766-b034-45f295d3f765` |
| Operator | coumarane |
| `main` at takeover | `b650b3e25227e9fd74afc85a7835dac5dc730a3b` |
| `main` before this report | `a519eee03901200e464e2eab3d9c92830a357177` |
| Final `main` | the squash commit of the pull request that adds this file |
| Open issues | #12, #53, #226 (and #230 until this report merges) |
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
| #226 outbox retry without backoff; mail never dead-letters | Filed; blocked on the `available_at` column in PR #146 | issue #226 |
| #230 this report | — | this PR |

Claude Code's own work, PRs #227, #229 and the fix commits in #99 and #146, was **self-reviewed only**.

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
| 6 | Medium | Retention invented a period by falling back to `created_at` for candidates who were never assigned. | Retention applies only to assigned candidates. No legal period is invented: the period is configurable per organization and is off by default. |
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

- Closed issues: 110 at the time of writing, including #223, #225 and #228. Merged pull requests: 114.
- Open:
  - **#12**: PR #99 needs independent review, then merge.
  - **#53**: PR #146 needs independent review, then merge.
  - **#226**: implement after #146.
- PRs #99 and #146 both add migration `0021`. Whichever merges second must renumber; the strict up-to-date check forces that. #146 should also call `skillforge.logs.outbox_failure` in its failure path.

## 5. Spec coverage

`specs/` holds 001–014. Specs 004 (platform administration and break-glass) and 014 (export and deletion) describe the unmerged PRs #99 and #146. Their acceptance criteria are met on those branches and not on `main`. The other specs are backed by merged issues, and their tests are in the integration suite. No spec overrides the SRS or an ADR.

## 6. Test results (2026-12-20, actual runs)

| Suite | Where | Result |
| --- | --- | --- |
| API unit | #228 branch (= `main` `a519eee` after squash) | exit 0 |
| API integration, Testcontainers PostgreSQL 17 | same | 190 passed |
| `scripts/tests` | same | 44 passed |
| Web typecheck, Vitest, build | #225 branch | pass; 214 tests |
| Playwright E2E (invite, take, score, publish through Mailpit, real Keycloak) | #225 branch on an isolated Compose stack | 1 passed (22.7 s), after the locator fix; **failed on `main` before it** |
| Backup and restore drill | same stack | pass; restored attempt `01a29284-…`; `productionRpoClaimed: false` |
| Audit chain verification, CLI | same stack, after E2E | verified for both organizations and the platform chain; 40 events, 0 failures |
| Two-stack isolation smoke with real Keycloak | #225 branch | pass |
| ruff, mypy | CI scope | pass |
| `pip-audit` (`scripts/ci/audit-dependencies.py`) | `main` | no known vulnerabilities |
| `npm audit` | `apps/web` | 0 vulnerabilities |
| Gitleaks, full history | `main` | pass |
| CI `api`, `web`, `quality` | PRs #224, #227, #229, #99, #146 | pass |

Not run in this session:

- an accessibility audit with an automated checker;
- a responsive-layout check at several viewport sizes;
- performance tests (none exist, see TESTING_STRATEGY section 7);
- the owner-visible browser walkthrough that is a Phase 1 exit criterion.

Out of CI scope: ruff reports one long line in `alembic/versions/0007_audit_chain.py`. CI lints only `src`, `tests` and `scripts`.

## 7. Security assessment

**Holds on `main`:**

- forced RLS with a non-bypass application role;
- cross-tenant 404;
- hashed session ids and invitation tokens;
- CSRF on every mutation;
- an answer-key guard on the candidate projection;
- immutable published versions, enforced by triggers;
- a tamper-evident audit chain that verifies;
- no candidate-controlled scoring;
- execution off;
- secret and dependency scans clean.

**Weak or open:**

- Platform administrators have no MFA enforcement on `main` until PR #99 merges.
- No deletion or anonymization job on `main` until PR #146 merges. A pending or deleted candidate's unused invitation is redeemable on `main` until then.
- Outbox consumers lack backoff, and mail has no dead letter (#226).
- The mail encryption key is derived from `SKILLFORGE_SESSION_SECRET`, so one secret serves two purposes. A separate `mail_key` exists but is only a fallback. Rotating the session secret makes queued invitation mail undecryptable. Recorded as debt, not filed as a defect.
- Traces and metrics are not implemented.
- No external penetration test or third-party review has been done.

## 8. Architectural compliance

- **Modular monolith (ADR):** yes.
- **Shared schema with forced RLS:** yes.
- **Server-authoritative time:** yes. Deadlines and grant expiry are set by the database or server clock.
- **Immutable published versions:** yes, by database triggers.
- **Advisory-only AI:** no AI evaluator exists.
- **Schema changes only through Alembic:** yes; migrations 0001–0020 on `main`.
- **No CTFd; no Kubernetes namespace treated as isolation:** yes.
- **Execution:** off.
- **Logging rule in AGENTS.md:** violated until #229, now met for logs.

## 9. Technical debt and known limitations

- The two `0021` migrations (#99 and #146) need renumbering when the second one merges.
- #226: outbox backoff and dead-lettering.
- One key serves both the session secret and mail encryption (section 7).
- No OpenTelemetry traces, no Prometheus metrics, and no per-task duration line.
- Member-invitation routes are not idempotent routes.
- The Playwright suite has a single journey and is not a required CI check.
- No automated accessibility test.
- `alembic/` is outside the lint scope.

## 10. Deployment readiness

| Level | Assessment | Evidence |
| --- | --- | --- |
| Feature completeness (Phase 1 scope) | **Nearly complete.** Platform administration with MFA (#12) and deletion (#53) are implemented but unmerged. #226 is open. | Sections 2–4 |
| Development | **Ready.** Isolated per-worktree stacks, real Keycloak, migrations, seeded data and green CI. | Section 6 |
| UAT | **Ready only after** #99 and #146 merge and #226 is fixed, and the owner has walked the examination flow in a browser, which is a Phase 1 exit criterion. Use synthetic data only. | Roadmap Phase 1 exit criteria |
| Production | **Not ready.** No production environment, no traces or metrics, no alerting, no measured RPO or RTO, no external security review, an unset license, and the open items above. | Sections 7 and 9 |

## 11. Outstanding human approvals

1. **Independent review and merge of PR #99.** It adds a privileged access mechanism, MFA and break-glass, so the owner said it must not merge before independent review.
2. **Independent review and merge of PR #146.** It adds irreversible deletion, under the same instruction.
3. Repository visibility: unchanged, waiting for the owner's plan decision.
4. License: unset.
5. Sign-off on the Phase 1 exit criterion "the owner has seen the examination flow in a browser".
6. Before any execution is enabled, the `SECURITY_ARCHITECTURE.md` checklist (Phase 2 entry gate).

## 12. Next milestone

Close Phase 1:

1. Review and merge #99 and #146; renumber the second `0021`.
2. Fix #226 on top of #146.
3. Run the full suite and the Playwright journey again on the resulting `main`.
4. The owner walks the browser flow.
5. Record the Phase 1 exit.

Phase 2 (practical execution) starts only after the owner accepts the security checklist.

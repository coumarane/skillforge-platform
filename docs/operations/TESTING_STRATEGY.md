# Testing strategy

| | |
| --- | --- |
| Status | Design strategy with an implemented API suite; verification evidence is in docs/reviews/001-remediation-report.md. |
| Version | 0.1.0 |
| Date | 2026-12-17 |

Tests exist to catch broken assessments, broken isolation, and broken scoring. Coverage percentages are not a goal. A high percentage that never creates two organizations is a failure.

## 1. Layers

| Layer | Scope | Tool | When |
| --- | --- | --- | --- |
| Unit | Domain rules, scoring math, state transitions, deadline logic | Pytest, Vitest | Every change |
| Integration | Repositories, RLS, Alembic upgrade, object-store adapter against MinIO | Pytest + Compose services | API changes |
| API contract | HTTP status, problem bodies, DTO shape, no answer keys in candidate JSON | Pytest HTTP client | Route changes |
| Authorization | Each protected route, wrong role, wrong tenant, candidate scope | Pytest | Route changes |
| End to end | Invite, take, score, publish in a browser | Playwright | Phase 1 exit and UI regressions |
| Evaluation | Strategy outcomes, timeouts, idempotent replay | Pytest | Strategy changes |
| Sandbox | Lifecycle, escape checklist, cleanup | Pytest against a real runtime | Phase 2, not mocked for the gate |
| Security regression | The mapping in the threat model | Pytest and the sandbox suite | Every phase exit |
| Migration | Upgrade head, immutability trigger, grants | Pytest | Every migration |
| Performance | A small budget on attempt read and exact-match | Pytest benchmark optional; k6 later | Before production, not before the first feature |
| Failure recovery | Kill worker after submit, kill worker mid-provision | Integration | Phase 1 outbox, Phase 2 workspace |

## 2. What is worth a test in Phase 1

Must:

- Exact match and proportional multi-match, including clamp at zero.
- Publish gate for manual criteria.
- Server deadline rejects a late submit even if the body says otherwise.
- Autosave conflict returns 409.
- Published challenge version content cannot be updated.
- Invitation cannot be redeemed twice and is not stored in the clear.
- Organization B cannot read organization A's candidate, challenge, attempt, or asset.
- A candidate cannot read another candidate's attempt in the same organization.
- An auditor cannot fetch a submission body.
- A platform administrator cannot fetch a submission without break-glass, and break-glass writes an audit row first.
- Candidate attempt JSON does not contain `correctOptionIds`.
- Outbox retry does not double the score.
- Deletion anonymizes the targeted candidate and not the neighbor.
- Log redaction removes a planted token.

Should:

- Permission seed matches the catalog.
- CSRF header missing on POST returns 403.
- Idempotency key replay returns the same body.
- Report CSV has no solution column.

Later phases add the execution checklist as tests that fail the build. A mock provider may exist for unit tests of the state machine. The security gate runs against the real runtime and refuses the mock.

## 3. Fixtures

Unit tests live outside `tests/integration/` and run without PostgreSQL. Integration tests require `SKILLFORGE_TEST_DATABASE=container`; no external or default development database is accepted. A new Testcontainers PostgreSQL 17.6 instance uses random credentials, a unique database, a loopback-only dynamic port and a session ownership label. Before migration the actual database/login/server system identifier is checked; every truncation rechecks the connection identity. Context cleanup and the Testcontainers reaper remove owned containers. Parallel sessions create different instances. See `docs/agents/TOOLING.md` for commands. These privileges are for trusted test infrastructure, not candidate execution.

The integration fixture asserts the actual application login is `skillforge_app` without superuser, BYPASSRLS, CREATEDB or CREATEROLE. A security regression checks forced RLS on tenant columns and append-only audit/erasure grants. Existing cross-tenant API and confidential-evaluation tests remain active.

- Two organizations, two users, one user in both, one candidate in each.
- One published single-choice version and one free-text version.
- A frozen clock for deadline tests.
- Mailpit for the invitation end-to-end test, or an in-memory notification port for API tests and Mailpit only in Playwright.

Tests do not use production dumps. Factories build the smallest graph.

## 4. Authorization tests

A route inventory test imports the FastAPI router and fails if a route lacks exactly one `public`, `signed_in`, or `requires` declaration, or if the declared access differs from the reviewed table in `apps/api/tests/test_authorization.py`. Public routes are `/health`, `/ready`, `/auth/login`, `/auth/callback`, `/auth/dev-login`, `/auth/login:invitation`, and `/invitations:redeem`. Session routes use `signed_in`. Every other route names a catalog permission.

A matrix test, not a snapshot of UI, calls every permission-declared route and every `signed_in` route with each role. A new route fails CI until it is added to the reviewed table and to the matching probe list. The examination-shell read of `GET /attempts/{id}` is included: the candidate projection must not contain `correctOptionIds`.

## 5. Tenant isolation tests

For each tenant-owned table the integration suite:

1. Inserts a row as organization A using the app role and the A GUC.
2. Switches the GUC to organization B.
3. Asserts `SELECT` by id returns zero rows.
4. Asserts `UPDATE` affects zero rows.

A second suite uses HTTP and the real session factory so a forgotten `SET LOCAL` in the request path is caught. RLS tests alone would miss a bug that uses the migration role by mistake. The API process in tests uses the `NOBYPASSRLS` role. A test fails the session if the role can bypass RLS.

## 6. End to end

Playwright runs against the isolated Compose stack. The committed journey is `apps/web/e2e/invite-take-score-publish.spec.ts`. Run it with `python3.13 scripts/dev/e2e.py` after `environment.py serve`. The script:

1. Creates disposable Keycloak staff users and invites them through the Members screen.
2. Signs those users in through Keycloak.
3. Creates a free-text challenge, a template and an event through the UI.
4. Invites two candidates and reads each examination URL from Mailpit's API.
5. Opens the first link in a fresh browser context, answers and submits.
6. Signs in as the interviewer, scores the free-text item, and publishes.
7. Asserts the candidate context sees the report and the second candidate context does not.

### Performance baseline

`scripts/dev/perf_baseline.py` records local p50 and p95 latency for the hot paths. Method and results: [PERFORMANCE_BASELINE.md](PERFORMANCE_BASELINE.md).

### Accessibility and responsive layout

`apps/web/e2e/quality.ts` provides `checkPage`. It runs axe-core (`@axe-core/playwright`, tags `wcag2a`, `wcag2aa`, `wcag21a`, `wcag21aa`) and fails on any serious or critical violation. It then resizes to 375x812, 768x1024 and 1440x900 and fails if the document scrolls horizontally. Moderate and minor findings, and the overflow at each width, are appended to `apps/web/test-results/quality.jsonl`, which is ignored by git.

- `staff-screens-quality.spec.ts` checks sign-in and twelve staff screens as the seeded `admin@acme.test`.
- The journey test checks the examination shell, the candidate report before and after publication, and the scoring screen.

axe covers only part of WCAG 2.1 AA. Keyboard flow, focus order and screen reader announcements still need a manual pass in the UAT checklist.

This test is the Phase 1 browser exit. It is not replaced by a screenshot. Required CI jobs remain `api`, `web` and `quality`; the Playwright path is run against a local isolated stack.

## 7. Performance

Design targets from the requirements are not gates until an environment exists. The first performance test, before production, is a script that reads an attempt and runs exact-match evaluation with thresholds at the NFR numbers. Failure creates a ticket, not a silent skip. Load testing a sandbox is a Phase 2 item with a quota so the test itself cannot fork-bomb the runner.

## 8. Failure recovery

| Scenario | Expected |
| --- | --- |
| Process killed after commit, client retries with the same idempotency key | One attempt, one submit |
| Worker killed after outbox insert | Evaluation completes after restart |
| Worker killed during a strategy with an expired lease | Row becomes `timed_out` or is retried if idempotent, never duplicated into the total |
| Phase 2 worker killed during `provisioning` | Reconciler moves the workspace to `failed` and destroy is attempted |
| Clock jump on the client | Deadline unchanged |

## 9. Practices

- Tests are deterministic. No sleep when an event or a poll can be used. A short sleep is a last resort and has a comment.
- Network calls to the real internet are not part of unit tests.
- Flakes are fixed or removed. Quarantine is visible and expires.
- A feature pull request names the backlog id and includes the tests that match the risk. A documentation-only change does not require Pytest.

## 10. Definition of "tested"

A behavior is tested when the command in CI runs the assertion and the assertion fails if the behavior is removed. A manual browser pass supplements UI work and is written down in the pull request. It is not a substitute for the isolation suite.

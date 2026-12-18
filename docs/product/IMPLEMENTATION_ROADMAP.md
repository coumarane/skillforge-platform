# Implementation roadmap

| | |
| --- | --- |
| Status | Phase 0 baseline |
| Version | 0.1.0 |
| Date | 2026-12-17 |

Each phase ends with a stop. The next phase starts only after the owner approves it. Estimates are engineering effort for a pair who already know the stack, not a commitment. They assume the proposed defaults in the requirements specification.

| Phase | Outcome | Effort range |
| --- | --- | --- |
| 0 | Design baseline | This change |
| 1 | Knowledge assessments on a multi-tenant control plane | 4–6 person-months |
| 2 | Practical coding and Linux tasks in an isolated workspace | 4–6 person-months, dominated by security |
| 3 | Cluster, IaC, pipeline, and package-based challenges | 4–7 person-months |
| 4 | Enterprise collaboration, reporting depth, advisory AI | 3–5 person-months |

Phases 2 and 3 slip if the isolation acceptance tests fail. That slip is preferable to enabling untrusted execution.

## Phase 0 — Foundation

**Status:** delivered as documents in this repository. No runtime.

Included:

- Requirements, stories, roadmap, and backlog.
- Architecture, data model, API, challenge, evaluation, and sandbox designs.
- Security, privacy, and threat model.
- Deployment, observability, testing, and recovery designs.
- ADRs and Cursor rules.

Definition of done is at the end of this document.

## Phase 1 — Core assessment platform

**Goal:** an organization can publish knowledge challenges, invite a candidate, run a timed attempt that survives refresh, score objective items, rubric-score written items, publish a basic report, and show an audit trail.

### Slice order

The order is a dependency chain. Do not start the web examination UI before the attempt API can save and reload a draft.

1. **Repository and local platform.** uv and npm workspaces, lint, typecheck, test runners, Docker Compose for PostgreSQL 17, Valkey, MinIO, Keycloak, and Mailpit. CI runs the same checks. No cloud accounts.
2. **API shell.** Settings, structured logging, correlation id, problem responses, health and readiness, OpenAPI published from the code.
3. **Schema and tenant context.** Initial Alembic revision, application role without `BYPASSRLS`, transaction-scoped organization setting, RLS policies, migration test.
4. **Identity.** OIDC authorization code with PKCE, server sessions, logout, membership resolution.
5. **Authorization.** Permission catalog, role seed, enforcement dependency, cross-tenant tests, auditor and candidate scope tests.
6. **Organizations, members, teams, retention settings, audit writer.**
7. **Challenges.** Draft, review, publish immutability, single-choice, multiple-choice, true/false, free text, scenario, confidential answer keys.
8. **Templates, events, assignments.**
9. **Invitations.** Hashed single-use tokens, mail capture, scoped candidate session.
10. **Attempts.** Snapshot, server deadline, draft autosave, confirm submit, expiry sweep.
11. **Evaluation.** Exact and multiple-answer strategies, manual rubric, evidence rows.
12. **Reports and CSV.** Publication blocked while mandatory manual scores are missing.
13. **Candidate export and deletion job.**
14. **Web application.** Staff shells and the candidate examination shell for knowledge items only. Browser verification of the invite-to-report path.

### Phase 1 does not include

- Monaco, xterm.js, or any candidate code execution.
- WebSocket terminal.
- Live observation.
- Entra-specific UX beyond "the issuer URL is configuration".
- PDF, radar charts, and challenge analytics.
- Challenge as Code CLI.
- Branding screens. The schema may store branding fields so Phase 4 does not rewrite identities.

### Phase 1 exit criteria

- The stories US-001, US-002, US-003, US-004, US-010, US-012, US-020, US-021, US-024, US-030, US-031, US-032, US-034, US-040, US-041, US-060, US-061, US-062, US-080, and US-081 pass their acceptance tests.
- A cross-tenant test proves organization B cannot read organization A's candidate, challenge, or attempt by id.
- A published challenge version cannot be updated in place.
- A submission after the server deadline is rejected.
- CI is green on lint, types, unit tests, migration test, and API tests.
- The owner has seen the examination flow in a browser.

## Phase 2 — Practical execution

**Goal:** a candidate can complete a programming or Linux task in a browser workspace, and a trusted evaluator scores it without running hidden tests inside the candidate environment.

Entry gate: the owner accepts the numbered security checklist in `docs/security/SECURITY_ARCHITECTURE.md` before the first real candidate command is executed. The threat model is the register those checks close. Until that gate, providers may run only in a developer fixture with execution disabled in shared environments.

Order:

1. Extract or extend the worker image so sandbox dependencies are not required in the API process.
2. Provider interface, state machine, outbox-driven reconciliation, expiry, and artifact collection.
3. First provider: isolated container runtime with the controls in ADR 0007.
4. Security tests: metadata IP blocked, no Docker socket, non-root, capability drop, hidden-test mount absent, quota enforced.
5. Candidate UI: editor, files, terminal, public tests, environment status, reconnect.
6. Programming, code-completion, code-review, Linux, and Docker challenge types that the first provider can honestly support.
7. Evaluation strategies for unit tests and script checks, running in the trusted plane.

Exit criteria: US-050, US-051, and US-070 pass, and the security checklist is signed. A chaos test kills a worker during provisioning and the workspace still reaches a terminal state (`failed` or `running`), never an orphan with no owner.

## Phase 3 — Advanced engineering assessments

**Goal:** Kubernetes, Terraform, CI/CD, Git, security-policy, SQL, system-design, and architecture-diagram challenges on the same platform, authored as packages.

Order:

1. Freeze `skillforge.io/v1` challenge schema and ship validation.
2. CLI: init, validate, package. Publish and import against the API.
3. Additional providers only where a challenge type cannot be hosted on the Phase 2 runtime. Dedicated Kubernetes and disposable VMs are the likely additions. Cloud account providers stay behind another approval because they can spend money.
4. Evaluation strategies for Kubernetes API, Terraform plan, and Conftest, each with timeouts and no candidate-supplied credentials for the control plane.
5. Diagram editor and structured system-design submission.

Exit criteria: US-071 and US-072 pass for at least one non-container provider and the package round-trip. Import of a package does not mark confidential paths as public.

## Phase 4 — Enterprise capabilities

**Goal:** the product is operable as a serious internal platform and is structurally ready for a hosted offering.

Includes live observation with disclosure, optional recording, PDF and radar charts, comparison without automated hiring rank, Entra ID documentation and a tested OIDC configuration, branding UI, cost attribution records, and an advisory AI evaluator behind a feature flag defaulting to off.

Exit criteria: US-063, US-082, and US-083 pass. AI cannot change an official score in a test that posts only the advisory payload. Observation without a candidate-visible flag fails closed.

## Cross-phase rules

- A later phase extends the Phase 1 model. It does not introduce a parallel candidate or scoring system.
- Challenge types register. They do not fork the attempt aggregate.
- New sandbox providers implement the existing interface.
- Every phase updates the threat model if it adds a trust boundary.
- Documentation status labels move from "not started" to "implemented" only with the verifying tests.

## Risks that move the roadmap

| Risk | Effect | Response |
| --- | --- | --- |
| Sandbox escape in testing | Phase 2 does not exit | Keep execution disabled, fix, retest |
| RLS gap found by the tenant suite | Phase 1 does not exit | Treat as a release blocker |
| Celery or driver incompatibility with Python 3.13 | Phase 1 setup slips by days | Fall back to Python 3.12 and record it in ADR 0003 |
| Owner rejects Valkey | Compose service changes | Keep the Redis protocol in application code |
| Coder license rejected | No schedule change | Coder stays a non-selected provider |
| Scope pressure to add the terminal in Phase 1 | Phase 1 quality drops and security work starts early | Refuse the terminal until Phase 2's gate |

## Recommended Phase 1 sequence

The backlog epic order **E1 → E11** matches the slice order above. The first milestone that a reviewer can click through is slice 14, and it should use a narrow challenge set: one single-choice item and one free-text item. Broadening to every Phase 1 type happens after that path is green, not before.

Suggested calendar for two engineers:

| Weeks | Focus |
| --- | --- |
| 1–2 | Slices 1–3: tooling, API shell, schema, RLS |
| 3–4 | Slices 4–6: OIDC, permissions, organizations, audit |
| 5–7 | Slices 7–9: challenges, assessments, invitations |
| 8–10 | Slices 10–13: attempts, scoring, reports, privacy jobs |
| 11–12 | Slice 14 and hardening: browser pass, tenant tests, fix list |

## Definition of done for Phase 0

Phase 0 is done when all of the following are true:

- The documents listed in the owner's Phase 0 deliverable set exist in this repository.
- Mermaid diagrams exist for system context, containers, components, deployment, entity relationships, assessment lifecycle, sandbox lifecycle, evaluation workflow, authentication and authorization, candidate invitation, trust boundaries, and CI/CD.
- ADRs exist for the twelve decisions named in the prompt.
- Cursor rules exist for architecture, frontend, backend, security, testing, database migrations, Terraform, and documentation.
- Requirements, permission names, lifecycle states, and phase boundaries do not contradict each other. The consistency check at the end of Phase 0 is recorded in the closing summary to the owner.
- No application runtime, infrastructure apply, or secret is included.
- The owner has been asked to approve Phase 1 and has not been assumed to have approved it.

Phase 0 does not claim that the design has been implemented, pentested, or legally reviewed.

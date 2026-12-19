# Known issues

Active bugs and findings belong on GitHub Issues. This list records gaps already visible in the repository so a new agent does not rediscover them as decisions.

| Area | Gap |
| --- | --- |
| Execution | `execution_enabled` is false. Workspace routes fail closed. The security checklist is not signed off. |
| Identity | Staff sign in through OIDC (Keycloak locally). Organization administrators invite, suspend and remove staff from the Members screen (E10-03). Demo accounts remain the five seeded users until an invitation is accepted. A session has one active organization; users with several staff memberships choose after sign-in and can switch from the staff shell. Every route declares its permission and a test enforces it (E2-05). Break-glass and platform administration are E2-06; a platform administrator with no organization membership cannot sign in yet. The Interviewer's scoped solution access is recorded but not enforced, because no route reads solutions yet. FastAPI's default `/docs` and `/openapi.json` are not API routes and carry no declaration. Login rate limits are E2-07. The local realm accepts any loopback port for the redirect URI; production realms must register exact URIs. |
| Web | The staff shell (E10-02) has navigation by role. Overview, Members, Challenges, Assessments and Reports have content. The candidate examination shell is at `/exam/invite` and `/exam/[attemptId]`, with a published report at `/exam/[attemptId]/report`. Candidates, Settings and Audit log are placeholders until E10-08. There is no platform administration screen. `proxy.ts` only checks that a session cookie exists; the shell and the API decide everything else. Pages use the E10-01 design system (tokens, light and dark themes, shared components in `apps/web/components/ui/`). Members, Challenges, Assessments, Reports and the examination shell use TanStack Query. Other pages do not yet use that stack. Strings for the member, challenge, assessment, examination and report screens live in `apps/web/lib/messages.ts`; other screens still inline copy. |
| API contract | No committed OpenAPI document. The design source is `docs/api/API_DESIGN.md`. |
| Tests | Unit tests are database-independent; integration tests require disposable Testcontainers PostgreSQL. Pytest covers the API flow. Vitest covers the web design system (dialog focus trap, field wiring, theme persistence, token contrast, data table row activation), the staff shell (navigation per role, candidate session, not found, organization switch, sign-in redirect), the Members screen (list, invite, suspend), the challenge library and editor, the assessment templates and events, the examination shell, the rubric and report screens, and the staff invitation landing. There is no committed Playwright suite yet (E11-02). The TestClient emits a Starlette deprecation warning about `httpx` versus `httpx2`. |
| CI administration | Workflows exist. The `main` ruleset requires `api`, `web` and `quality`, squash merges, up-to-date branches, resolved conversations, zero required approvals and no bypass. See `docs/operations/REPOSITORY_GOVERNANCE.md`. |
| Spec Kit | Not installed, by [ADR 0013](../adr/0013-specification-driven-development.md). |
| License | Unset. |
| GitHub organization | The remote is `coumarane/skillforge-platform`, not `skillforge-labs/skillforge-platform`. |

Do not turn a row into an in-progress task by editing this file. Open or claim a GitHub Issue.

Remediation verification and remaining tool/runtime compatibility limitations are recorded in `docs/reviews/001-remediation-report.md`. The default MinIO release could not be pulled during remediation; an existing local digest was used explicitly for the isolation smoke test.

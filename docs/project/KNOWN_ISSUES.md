# Known issues

Active bugs and findings belong on GitHub Issues. This list records gaps already visible in the repository so a new agent does not rediscover them as decisions.

| Area | Gap |
| --- | --- |
| Execution | `execution_enabled` is false. Workspace routes fail closed. The security checklist is not signed off. |
| Identity | Staff sign in through OIDC (Keycloak locally). There is no staff-management UI yet: accounts are the five seeded demo users (E3-01). A session has one active organization; users with several staff memberships choose after sign-in and can switch (E2-04). The staff shell with role navigation is E10-02. Login rate limits are E2-07. The local realm accepts any loopback port for the redirect URI; production realms must register exact URIs. |
| Web | The exam and staff pages cover the invite-to-report path and use the E10-01 design system (tokens, light and dark themes, shared components in `apps/web/components/ui/`). There is no data table component yet; it lands with the first list screen. Pages do not yet use the TanStack Query, React Hook Form, and Zod setup required by `.cursor/rules/frontend.mdc`, and strings are not yet in a message module. |
| API contract | No committed OpenAPI document. The design source is `docs/api/API_DESIGN.md`. |
| Tests | Unit tests are database-independent; integration tests require disposable Testcontainers PostgreSQL. Pytest covers the API flow. Vitest covers the web design system (dialog focus trap, field wiring, theme persistence, token contrast). There is no committed Playwright suite yet (E11-02). The TestClient emits a Starlette deprecation warning about `httpx` versus `httpx2`. |
| CI administration | Workflows exist. Required checks and branch protection are not configured on GitHub. |
| Spec Kit | Not installed, by [ADR 0013](../adr/0013-specification-driven-development.md). |
| License | Unset. |
| GitHub organization | The remote is `coumarane/skillforge-platform`, not `skillforge-labs/skillforge-platform`. |

Do not turn a row into an in-progress task by editing this file. Open or claim a GitHub Issue.

Remediation verification and remaining tool/runtime compatibility limitations are recorded in `docs/reviews/001-remediation-report.md`. The default MinIO release could not be pulled during remediation; an existing local digest was used explicitly for the isolation smoke test.

# Changelog

All notable changes to SkillForge are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and the project follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.1.0-rc.1] - 2026-12-21

Phase 1 release candidate: a self-hosted assessment platform for knowledge and written items, with no code execution. It is tagged `v0.1.0-rc.1` and published as a GitHub pre-release. It has no packages and no deployment. Pull request numbers refer to `coumarane/skillforge-platform`. The tag points to the commit that merges this release record. Its application code is identical to `2d4b0a2`, the commit where the full regression suite was run. The final `v0.1.0` release waits for the owner's UAT walkthrough.

### Added

- **Identity and organizations.**
  - Staff sign in through OIDC (Keycloak locally) with server sessions and hashed session ids (#5).
  - Every route declares a permission (#11). Staff choose and switch organizations (#8) in a role-based shell (#9) with light and dark themes (#6).
  - Login and invitation redemption are rate-limited (#93).
- **Organization administration.**
  - Members, invitations, roles, suspension with session revocation (#95, #138), and teams (#100, #165).
  - Settings: region, invitation lifetime, quotas, privacy notice and purpose note (#94, #153, #214).
  - Organizations can be suspended (#109).
- **Platform administration.** Organization lifecycle routes for platform administrators, who need a second factor. Break-glass access to submissions is time-bounded, revocable, and audited in both the platform and the tenant audit trail (#99, #249).
- **Challenge authoring.**
  - Item types: single choice, multiple choice and true/false (#101); free text and scenario with named rubric criteria and weights (#102, #209).
  - Metadata, categories and skills (#105, #181); public and confidential assets (#107, #182).
  - Review and publish, with published versions immutable in the database (#106). Preview (#133), duplicate (#134), new versions (#173) and prerequisites (#135, #174).
  - Instructions are rendered as sanitized Markdown (#220, #227).
- **Assessments and invitations.**
  - Templates with weights, mandatory flags and completion counts (#110, #131, #164, #194, #199).
  - Asynchronous and live windows (#111, #200). Cancel, reschedule and close (#121, #154, #163).
  - Single and batch invitations by email with single-use hashed tokens (#108, #132, #222). Accommodations (#116).
- **Examination.**
  - Attempt snapshots with randomized order (#120) and autosave with version conflicts (#113).
  - Server-authoritative deadlines (#116), confirmed idempotent submit (#117), expiry sweep (#119).
  - Tools policy (#118) and public assets (#187) in the exam shell (#141). Candidates can export their own data (#221).
- **Scoring and reports.**
  - Exact-match and multiple-answer strategies, with all-or-nothing or proportional scoring (#103, #124, #210).
  - Manual rubric scoring (#125); evaluation from the outbox (#126); weighted totals (#127).
  - Automated scores shown with their strategy and version (#211). Follow-up notes (#212).
  - Report publication with CSV export (#141, #143).
- **Candidates and privacy.**
  - Profiles, job positions and status transitions (#97, #104, #180, #188). Withdraw and archive (#167). Legal hold (#193).
  - Per-candidate export (#136, #143).
  - Asynchronous deletion and anonymization, from the API and the candidates screen (#146, #243).
  - Automatic retention deletion per organization, off by default and with no default period (#240).
- **Audit and operations.**
  - Append-only, hash-chained audit log with a verification CLI and screen (#98, #143). Structured JSON logs (#229).
  - Outbox retries with exponential backoff, jitter and dead-lettering (#238).
  - Local backup and restore drill (#80). Isolated per-worktree local stacks.
  - UAT environment with synthetic data and an owner checklist (#244).
- **Quality.**
  - Typed request validation (#84), Idempotency-Key support (#83, #166), and an authorization matrix (#144).
  - Playwright browser tests, including axe-core accessibility and layout checks at three widths (#145, #239). A local performance baseline (#241).
  - Dependency and secret scanning (#79).

### Security

- Forced row-level security on every tenant table; cross-tenant access returns 404.
- The application database role has no fixed password (#81). CORS and the API docs are restricted outside local (#82).
- The candidate view never contains answer keys. Scores are never taken from the candidate's client.
- Platform administrator sessions are limited (#254):
  - a 60-minute maximum and a 15-minute idle timeout;
  - a sign-in no more than 5 minutes old, with both factors, before creating or suspending an organization or opening break-glass access;
  - break-glass grants last at most 30 minutes.

  All four limits are configurable and enforced on the server.
- Candidate erasure works from the candidate's immutable id and organization, never from a supplied email. Notifications carry a tenant-scoped candidate reference. Stale, held and concurrent deletion requests are refused or skipped and audited (#255).
- Erasures are also recorded in a ledger outside the backup boundary (#256, ADR 0015). After a restore, the API and worker fail closed with 503 until `skillforge erasures reconcile` re-applies the erasures that the backup lacks.
- Untrusted code execution is **off**. The Phase 2 entry gate (`docs/security/SECURITY_ARCHITECTURE.md` checklist) has not been run or signed.

### Known limitations

- Not production-ready. There is no production environment, traces, metrics or alerting, no measured RPO or RTO, and no external security review or penetration test.
- The license is unset.
- Organization lifecycle and break-glass have API routes but no screens.
- Production must run the erasure ledger on a separate PostgreSQL instance with its own credentials and backups. Locally it is a second database in the same container, so a lost Docker volume loses both.
- Platform administrator re-authentication was verified against the local Keycloak only.
- The owner's Phase 1 browser walkthrough has not been done. See `docs/operations/UAT_ACCEPTANCE_CHECKLIST.md` and `docs/reports/SKILLFORGE_PHASE1_COMPLETION.md`.

## [0.0.1] - 2026-12-17

### Added

- Phase 0 product and architecture baseline.
- Software requirements, user stories, roadmap, and implementation backlog.
- System, data, API, challenge, evaluation, sandbox, frontend, and backend designs.
- Security architecture, threat model, and privacy design for GDPR-oriented recruitment use.
- Operations designs for deployment, observability, testing, and disaster recovery.
- Architecture decision records for the control plane, tenancy, authentication, execution, and evaluation.
- Initial Cursor project rules.

This historical entry was first published as `0.1.0` and renamed `0.0.1` on 2026-12-21, so that Phase 1 can carry `0.1.0`. It was never tagged. No application runtime is included in this version. Feature completion claims start only after the relevant phase is implemented and verified.

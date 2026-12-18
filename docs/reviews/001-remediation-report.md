# Review 001 remediation report

| Field | Value |
| --- | --- |
| Review | [001 collaboration foundation review](001-collaboration-foundation-review.md) |
| Branch | `fix/review-001-collaboration-foundation` |
| Base | `907ef31` |
| Date | 2026-12-18 |
| Scope | Local controls and regression tests only. No remote GitHub changes were made. |

This report records how each finding of review 001 was addressed and what was actually verified on this machine. It does not certify remote CI, branch protection, live MCP connections or cross-client skill discovery. An independent reviewer should confirm the dispositions before the pull request is merged.

## Finding dispositions

| # | Finding | Disposition | Evidence |
| --- | --- | --- | --- |
| 1 | Ownership check did not verify owner, state or session | Fixed. `scripts/worktrees/manage.py` requires the expected repository, an open issue, exactly the approved human assignee, and a human-approved assignment naming operator, agent and session UUID. A local lock record rejects a second session for the same issue. A read followed by a comment is still not an atomic remote claim; serialization relies on the human-approved assignment block. | `scripts/tests/test_worktrees.py` |
| 2 | Secret scan failed open and leaked matches | Fixed. Replaced by pinned Gitleaks 8.24.2 through `scripts/ci/scan-secrets.py`, covering the working tree and reachable history. Execution errors, findings and version mismatch return nonzero. Raw scanner output is suppressed. Inline `gitleaks:allow` and `.gitleaksignore` are disabled. | `scripts/tests/test_validation.py` (error injection, redaction, concurrency) |
| 2a | Scanner false positive on deployment prose ("Valkey-compatible broker") | Proposed exception, needs human review. `.gitleaks.toml` allowlists only the `generic-api-key` rule, only on the exact path `docs/operations/DEPLOYMENT_STRATEGY.md`, and only for that complete line (AND condition). Owner and review date (2027-03-18) are recorded. | `test_exact_prose_exception_does_not_allow_secrets_in_same_file`: a synthetic key added to the same file still fails |
| 3 | Runtime port collisions; tests could truncate the dev database | Fixed. `scripts/dev/environment.py` creates a random Compose project per environment with OS-assigned ports for every service, including Mailpit and the MinIO console. Integration tests refuse to run unless `SKILLFORGE_TEST_DATABASE=container` and the connected identity matches the disposable Testcontainers instance. Unit tests no longer depend on a database. | `apps/api/tests/test_database_safety.py`; isolation smoke test below |
| 3a | Next.js rewrote tracked `apps/web` files during the smoke test, and two dev servers cannot share one directory | Fixed. `scripts/dev/serve.py` runs each environment's web server from a private copy in `.local/<project>/web` (copy-on-write clone where supported), with Turbopack's root pinned to that copy. Symlinked source directories were tried and rejected: the Next 16 dev server hung at startup. `environment.py cleanup` removes the copy. Restart the server to pick up source edits. | Smoke test: working tree unchanged and no project directories left behind |
| 4 | CI lacked least privilege and supply-chain controls | Fixed. Both workflows declare `permissions`, pin actions by SHA, disable persisted checkout credentials and setup-uv caches, use `uv run --locked`, and run Python and npm dependency audits plus zizmor. | `actionlint` and `zizmor --offline` below |
| 5 | MCP examples did not implement claimed restrictions | Fixed in examples. GitHub uses the read-only endpoint, packages are version-pinned, and Playwright is headless, isolated and limited to localhost origins. Credential scoping remains an operator responsibility. | `docs/agents/examples/mcp/` |
| 6 | Client MCP schema defects | Fixed. Claude HTTP entry has `"type": "http"`; Cursor uses `${env:GITHUB_TOKEN}`. No live client startup was performed. | Files only |
| 7 | OpenAPI gate accepted invalid documents | Fixed. `scripts/ci/check-openapi.py` validates with `openapi-spec-validator`, rejects external references and checks drift against the live schema once a canonical document is committed. With no committed contract it reports `PRE-CONTRACT` rather than passing silently. | `scripts/tests/test_validation.py` |
| 8 | Worktree removal did not verify merge into `main` | Fixed. Removal checks `git merge-base --is-ancestor` against the approved target before deleting a branch. | `scripts/tests/test_worktrees.py` |
| 9 | Authoritative documents contradicted implemented state | Fixed. `TESTING_STRATEGY.md`, `SECURITY.md`, `SECURITY_ARCHITECTURE.md`, `PROJECT_STATUS.md` and `KNOWN_ISSUES.md` describe the current implementation, and the reporting destination is `coumarane/skillforge-platform`. | Documentation link check below |
| 10 | Feature skill worktree sequencing contradiction | Fixed. `implement-feature` verifies ownership, then creates the worktree, or verifies an existing reserved one. | `.agents/skills/implement-feature/SKILL.md` |
| 11 | Portable skill discovery not demonstrated | Partly addressed. `docs/agents/TOOLING.md` documents prerequisites, symlink settings, a Windows wrapper fallback (`check-skills.py --wrappers`) and smoke checks. Discovery inside each client was not exercised. | `python3 scripts/agents/check-skills.py` |

## Validation run on 2026-12-18

Run from the repository root on macOS arm64 unless noted.

| Command | Result |
| --- | --- |
| `uv run --locked --project apps/api ruff format --check apps/api/src apps/api/tests scripts` | Passed, 30 files |
| `uv run --locked --project apps/api ruff check apps/api/src apps/api/tests scripts` | Passed |
| In `apps/api`: `uv run --locked mypy src` | Passed, 11 source files |
| `uv run --locked --project apps/api pytest -q scripts/tests` | 30 passed, 1 fork deprecation warning |
| In `apps/api`: `uv run --locked pytest -q tests --ignore=tests/integration` | 14 passed |
| In `apps/api`: `SKILLFORGE_TEST_DATABASE=container uv run --locked pytest -q tests/integration` | 8 passed against disposable Testcontainers PostgreSQL; Starlette `httpx` deprecation warning |
| `uv run --locked --project apps/api python scripts/ci/check-openapi.py` | `PRE-CONTRACT`: no canonical document approved |
| `bash scripts/ci/scan-secrets.sh` and `--mode history` | Both passed |
| `python3 scripts/ci/check-doc-links.py` | Passed after this report was added |
| `.local/bin/shellcheck scripts/worktrees/*.sh scripts/ci/*.sh` | Passed |
| `.local/bin/actionlint` | Passed |
| `uv run --locked --project apps/api zizmor --offline .github/workflows` | No findings |
| `SKILLFORGE_DEV_MINIO_IMAGE=minio/minio@sha256:a1ea29fa… python3 scripts/dev/smoke-isolation.py --servers` | Passed: two concurrent environments, disjoint ports, both API `/health` 200, both web pages 200, unauthenticated proxy rejected; working tree unchanged |

## Limitations

- The configured MinIO release image could not be pulled. The smoke test used an existing local image pinned by digest (`minio/minio` `RELEASE.2025-04-22T22-12-26Z`). This is not a fresh-machine bootstrap pass.
- Remote workflow runs, branch protection and required checks are not verified or enabled.
- GitHub ownership checks were exercised with synthetic issue documents, not against live issues.
- No browser walkthrough of the UI was performed for this change; the smoke test only checks HTTP status.
- MCP examples and client skill discovery were not started inside Claude Code, Cursor, Codex, Gemini or Copilot.
- The Gitleaks exception in finding 2a needs independent human approval before merge.

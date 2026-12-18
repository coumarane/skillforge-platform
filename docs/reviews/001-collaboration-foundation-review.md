# Independent collaboration foundation review — original response

Archived on 2026-12-18 before remediation. The response below is preserved as historical review evidence, including original absolute file links, commands, findings and limitations. Those paths/line numbers describe the pre-remediation tree. The remediation report records subsequent corrections; this archive does not override current instructions.

````text
**Executive summary**

**No-Go for accepting this as a reliable parallel-agent foundation yet.** The documentation structure is sound, but ownership enforcement, secret scanning, runtime isolation, and CI hardening need corrections.

No files were changed, no remote writes were performed, and candidate execution remained disabled.

Reviewed state:

- Branch: `main`; HEAD: `907ef31`.
- One commit in local history; one worktree.
- 13 modified tracked files, plus untracked collaboration assets.
- The foundation is pending working-tree content, not a separately committed, reproducible change.
- GitHub issue and PR reads failed, so remote ownership and review evidence could not be verified.

**Overall readiness**

The canonical guide, historical-prompt wrapper, shared skill bodies, specification templates, and handover format provide a useful foundation. ADR 0013 correctly avoids installing Spec Kit and keeps task status on GitHub.

However, several documented safeguards are conventions rather than enforced controls. Six independent logic tests passed; the PostgreSQL integration suite remains unverified in this review.

**Critical findings**

None established within the reviewed scope. This is not a production security certification.

**High-priority findings**

1. **Ownership verification does not establish who owns the work or prevent concurrent agents.**  
   [check-ownership.sh:17](/Users/coumaranecouppane/Dev/skillforge-platform/scripts/worktrees/check-ownership.sh:17)

   The script only checks that there is exactly one assignee. It accepts a closed issue and an issue assigned to somebody else. Two agents using the same human account also pass; different branch descriptions let both create worktrees for the same issue.

   **Evidence:** synthetic cases returned `0` for both an open and closed issue assigned to `someone-else`.

   **Correction:** verify the expected repository, open state, assignee, and human-designated agent/session. Establish an explicit serialized assignment procedure. A read followed by a comment is not an atomic claim.

2. **Secret scanning fails open and exposes matches.**  
   [scan-secrets.sh:8](/Users/coumaranecouppane/Dev/skillforge-platform/scripts/ci/scan-secrets.sh:8)

   Any nonzero `git grep` result is treated as “no secrets,” including scanner errors. Matches are written to a shared `/tmp/skillforge-secret-scan.txt` and printed verbatim into logs. Concurrent scans can overwrite each other’s output.

   **Evidence:** simulated `git grep` exit `2` produced scanner exit `0` and “no high-confidence secret patterns.”

   **Correction:** distinguish no-match from execution failure, redact findings, remove the shared output path, and use a maintained scanner with deliberate history coverage. The current working-tree pattern scan found no matches; that does not establish absence of secrets.

3. **Runtime isolation instructions can collide, and tests can truncate the ordinary development database.**  
   [WORKFLOW.md:55](/Users/coumaranecouppane/Dev/skillforge-platform/docs/agents/WORKFLOW.md:55), [conftest.py:13](/Users/coumaranecouppane/Dev/skillforge-platform/apps/api/tests/conftest.py:13), [config.py:14](/Users/coumaranecouppane/Dev/skillforge-platform/apps/api/src/skillforge/config.py:14)

   Port bands overlap after **1,000**, not 10,000: PostgreSQL for issue 1001 and Valkey for issue 1 both use `21001`. Mailpit and MinIO’s console are omitted from the allocation table. Compose still has fixed ports and database settings.

   Pytest automatically migrates and truncates its configured database without requiring a disposable test target. Defaults point at the normal local `skillforge` database.

   **Correction:** provide a complete, validated local-stack configuration and require an explicitly disposable database before destructive fixtures run. Separate database-independent unit fixtures from integration fixtures.

4. **CI does not explicitly enforce least privilege or the documented supply-chain policy.**  
   [quality.yml:3](/Users/coumaranecouppane/Dev/skillforge-platform/.github/workflows/quality.yml:3), [api.yml:3](/Users/coumaranecouppane/Dev/skillforge-platform/.github/workflows/api.yml:3)

   Both workflows omit `permissions`, use action tags instead of immutable SHAs, and leave checkout credential persistence at its default. `uv run` does not enforce lockfile freshness with `--locked`. Dependency scanning is absent.

   The existing API workflow shares these problems. Their exploitability depends partly on repository defaults, which could not be verified.

   **Correction:** declare minimum permissions, disable persisted checkout credentials, pin actions and tooling, enforce lockfiles, and add dependency checks.

   Positive: workflows use `pull_request`, not `pull_request_target`, run on GitHub-hosted runners, and do not explicitly inject deployment secrets.

**Medium-priority findings**

5. **MCP examples do not implement their claimed restrictions.**  
   [TOOLING.md:48](/Users/coumaranecouppane/Dev/skillforge-platform/docs/agents/TOOLING.md:48), [claude.mcp.json:3](/Users/coumaranecouppane/Dev/skillforge-platform/docs/agents/examples/mcp/claude.mcp.json:3), [codex-mcp.toml:4](/Users/coumaranecouppane/Dev/skillforge-platform/docs/agents/examples/mcp/codex-mcp.toml:4)

   The examples contain no explicit GitHub read-only restriction or repository-scoped credential requirement, no enforced localhost-only browser boundary, and unversioned `npx` packages. They are inactive examples, so this is not evidence of an active privileged connection.

   **Correction:** make examples safe to copy: explicit read-only configuration, repository-limited credentials, pinned packages, and enforceable browser/network restrictions. Describe any remaining controls as operator responsibilities.

6. **Agent-specific MCP configuration has compatibility defects.**  
   [claude.mcp.json:4](/Users/coumaranecouppane/Dev/skillforge-platform/docs/agents/examples/mcp/claude.mcp.json:4), [cursor.mcp.json:6](/Users/coumaranecouppane/Dev/skillforge-platform/docs/agents/examples/mcp/cursor.mcp.json:6)

   Claude’s HTTP entry lacks `"type": "http"`; its documentation explicitly says URL entries without a type fail. Cursor’s example uses `${GITHUB_TOKEN}` rather than the documented `${env:GITHUB_TOKEN}` interpolation.

   **Correction:** use client-specific schemas and record successful startup checks for supported client versions. JSON parsing alone does not validate client configuration. Sources: [Claude MCP documentation](https://code.claude.com/docs/en/mcp), [Cursor MCP documentation](https://cursor.com/docs/context/mcp).

7. **The API contract gate accepts invalid OpenAPI documents.**  
   [check-openapi.py:8](/Users/coumaranecouppane/Dev/skillforge-platform/scripts/ci/check-openapi.py:8)

   The script checks JSON syntax only and succeeds when the file is absent.

   **Evidence:** a synthetic `{}` document returned exit `0`.

   **Correction:** validate OpenAPI structure and contract drift, or explicitly classify this as an optional JSON-syntax check rather than a contract gate.

8. **Worktree cleanup does not verify merge into `main`.**  
   [remove-worktree.sh:31](/Users/coumaranecouppane/Dev/skillforge-platform/scripts/worktrees/remove-worktree.sh:31)

   `git branch -d` can judge merge status against a configured upstream, rather than `main`. A branch pushed upstream but never merged into trunk can therefore lose its local branch under the “delete merged branch” option.

   **Correction:** explicitly verify ancestry against the approved target before removing the worktree and branch.

   Positive: scripts contain no force deletion, hard reset, or `git clean`; dirty worktrees are rejected.

9. **Authoritative documents still contradict the implemented state.**  
   [TESTING_STRATEGY.md:5](/Users/coumaranecouppane/Dev/skillforge-platform/docs/operations/TESTING_STRATEGY.md:5), [SECURITY.md:3](/Users/coumaranecouppane/Dev/skillforge-platform/SECURITY.md:3)

   The testing strategy says no tests exist. The security policy says no runnable application exists and directs private reports to the organization repository that project status says has not been adopted. The strategy also requires an explicit application-role bypass assertion that the current tests do not contain.

   **Correction:** distinguish design requirements from implemented controls, update the reporting destination, and add missing security assertions.

**Low-priority findings**

10. **The feature skill has contradictory worktree sequencing.**  
    [implement-feature/SKILL.md:16](/Users/coumaranecouppane/Dev/skillforge-platform/.agents/skills/implement-feature/SKILL.md:16)

    Its precondition requires an existing issue worktree, then its procedure tells the agent to create that worktree. Make creation conditional or place it before that precondition.

11. **Portable skill discovery is not demonstrated.**  
    [TOOLING.md:7](/Users/coumaranecouppane/Dev/skillforge-platform/docs/agents/TOOLING.md:7)

    All 11 relative Claude symlinks resolve locally, but Windows checkouts without symlink support can materialize unusable link files. No supported-client/version matrix or Windows fallback is documented.

    **Correction:** document Bash/Python/Git prerequisites, supported checkout settings, and discovery smoke checks.

**Compatibility assessment**

| Agent | Assessment |
|---|---|
| Cursor | Canonical guide and rules exist; MCP interpolation needs correction. Native discovery was not exercised. |
| Claude Code | Import adapter and all 11 skill links resolve locally; HTTP MCP entry needs correction. |
| Codex | Skills were discoverable in this session; TOML parses. `agents.enabled` is valid in the current schema, though `features.multi_agent_v2` can take precedence, so “disables spawned subagents” is not unconditional. [Schema](https://developers.openai.com/codex/config-schema.json) |
| Gemini | `GEMINI.md` uses the documented import form; runtime discovery was not exercised. [Documentation](https://geminicli.com/docs/cli/gemini-md/) |
| Copilot | Repository instructions exist; actual skill support depends on client/version and was not exercised. [Documentation](https://docs.github.com/en/copilot/concepts/customizations/agent-skills) |

**Actual validation results**

Commands ran from the repository root unless identified as running from `apps/api`. Existing virtual-environment executables were used to avoid dependency installation and lockfile changes.

| Command/check | Exit | Result |
|---|---:|---|
| `git diff --check` | 0 | Passed |
| `apps/api/.venv/bin/ruff format --check --no-cache apps/api/src apps/api/tests` | 0 | 14 files formatted |
| `apps/api/.venv/bin/ruff check --no-cache apps/api/src apps/api/tests` | 0 | Passed |
| API: `./.venv/bin/mypy --cache-dir=/dev/null src` | 0 | 11 source files passed |
| `python3 -B scripts/ci/check-doc-links.py` | 0 | 74 files checked |
| `python3 -B scripts/ci/check-openapi.py` | 0 | No document; skipped validation |
| `bash -n` separately for each of five shell scripts | 0 each | Syntax passed |
| API: `PYTHONDONTWRITEBYTECODE=1 ./.venv/bin/pytest --collect-only -p no:cacheprovider` | 0 | 13 tests collected |
| API: `PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src ./.venv/bin/pytest --noconftest -p no:cacheprovider tests/test_logic.py` | 0 | **6 passed in 0.07s** |
| In-memory JSON/TOML/YAML, skill metadata and symlink checks | 0 | Parsed successfully; 11 links resolved |
| In-memory Python AST comparison against HEAD | 0 | Seven changed Python files unchanged except annotation-only differences |
| Scanner with temporary-file destination replaced in memory by `/dev/null` | 0 | No pattern matches |
| Ownership fault cases | 1/0/0/1 | Zero owners rejected; wrong owner accepted; closed issue accepted; two owners rejected |
| Scanner error injection / synthetic empty OpenAPI document | 0 / 0 | Both incorrectly accepted |
| `gh issue list --state all --limit 30 --json number,title,state,assignees` | 1 | GitHub connection failed |
| `gh pr list --state all --limit 10 --json number,title,state,headRefName` | 1 | GitHub connection failed |

The PostgreSQL suite was **not run** because its fixtures migrate and truncate the configured database. No disposable review database was established. `--noconftest` was used only for the six fixture-independent logic tests; this is not a full-suite pass. Collection emitted the documented Starlette/httpx deprecation warning.

The application changes are formatting plus an annotation; no functional change was identified. The mypy configuration additionally suppresses missing-import errors for YAML/Celery.

**Remaining risks and recommendation**

- Original-prompt preservation cannot be proved byte-for-byte: the historical file is untracked and no independent original exists in local history.
- Remote ownership, branch protection, required checks, and CI execution remain unverified.
- Cross-platform checkouts, actual worktree creation/removal, browser behavior, and PostgreSQL integration remain untested here.
- Web gates and broader security scanning remain acknowledged gaps.
- Final Git status matched the initial pending-change list.

**No-Go for foundation acceptance.** Correct the high-priority controls, resolve the MCP defects, and obtain disposable PostgreSQL and cross-client validation before declaring it ready for parallel development.

Corrections await your approval.
````

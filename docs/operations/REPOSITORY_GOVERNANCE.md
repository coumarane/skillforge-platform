# Repository governance

The owner approved this configuration for `coumarane/skillforge-platform` on 2026-12-19. Agents do not change remote settings. The owner applies each one, or approves the specific change.

## Settings

| Setting | Value |
| --- | --- |
| Merge methods | Squash only. The squash commit takes the pull request title and body. |
| Merged branches | Deleted automatically on GitHub. Local branches and worktrees are removed with `scripts/worktrees/remove-worktree.sh`. Squash merges fail the ancestry check, so a human deletes the local branch. |
| Dependabot | Vulnerability alerts and security updates enabled. |
| Visibility | Public today. Private is approved, once the plan check below passes. |
| `main` | The ruleset below, applied once the renamed checks pass on `main`. |

## Ruleset for `main`

- Changes reach `main` only through a pull request.
- The `api`, `web` and `quality` checks pass, reported by GitHub Actions, on a branch that is up to date with `main`.
- Every review conversation is resolved.
- No force pushes. `main` cannot be deleted.
- Zero required approvals. Both agents act through the owner's account, and GitHub does not count an author's own approval. This is temporary. A Claude Code review on the pull request is still mandatory before the owner merges (`docs/agents/COLLABORATION.md`).
- No bypass actors.

The checks are required only after they have run under these names and passed on `main`. The ruleset, as sent to `POST /repos/coumarane/skillforge-platform/rulesets`:

```json
{
  "name": "main",
  "target": "branch",
  "enforcement": "active",
  "conditions": { "ref_name": { "include": ["~DEFAULT_BRANCH"], "exclude": [] } },
  "bypass_actors": [],
  "rules": [
    { "type": "deletion" },
    { "type": "non_fast_forward" },
    {
      "type": "pull_request",
      "parameters": {
        "required_approving_review_count": 0,
        "dismiss_stale_reviews_on_push": false,
        "require_code_owner_review": false,
        "require_last_push_approval": false,
        "required_review_thread_resolution": true,
        "allowed_merge_methods": ["squash"]
      }
    },
    {
      "type": "required_status_checks",
      "parameters": {
        "strict_required_status_checks_policy": true,
        "required_status_checks": [
          { "context": "api", "integration_id": 15368 },
          { "context": "web", "integration_id": 15368 },
          { "context": "quality", "integration_id": 15368 }
        ]
      }
    }
  ]
}
```

`15368` is the GitHub Actions app. Pinning it stops another integration from reporting a check with the same name.

## Visibility and plan

On GitHub Free, a private repository cannot enforce rulesets or branch protection. A private repository owned by a personal account also loses GitHub secret scanning and push protection. Those need GitHub Advanced Security, which is available only to organizations. The CI secret scan (`scripts/ci/scan-secrets.sh`) runs either way. Make the repository private only after confirming that the account plan enforces the ruleset. Then check that the ruleset still reports `enforcement: active`.

## Assignments

The owner records assignments with `scripts/worktrees/assign.py`. See `docs/agents/WORKFLOW.md`.

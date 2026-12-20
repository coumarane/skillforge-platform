# Temporary autonomous Cursor mode — 2026-12-19

> Superseded on 2026-12-20 by [SOLE_AGENT_MODE_2026-12-20.md](SOLE_AGENT_MODE_2026-12-20.md). Kept as the record of that session.

The owner authorized this temporary mode on 2026-12-19. It lasts until the owner ends it. It does not replace the operating model in `docs/agents/COLLABORATION.md`.

## What changes

- Cursor performs specification and implementation work during this session.
- Cursor may write assignment blocks with `scripts/worktrees/assign.py`, create isolated worktrees, open pull requests, and squash-merge validated changes.
- Independent Claude Code reviews are deferred until the next review session. A Cursor self-review is not an independent review.
- Every merge in this mode stays pending retrospective independent review.

## What stays mandatory

- Approved ADRs, tenant isolation, hashed tokens, candidate projections, and the execution gate.
- Ownership verification, isolated worktrees, and the `main` ruleset.
- Required checks `api`, `web` and `quality`. No bypass, no direct push to `main`.
- Security-sensitive changes that introduce a new trust boundary, a privileged access mechanism, or irreversible data deletion stay unmerged until independently reviewed.

## What resumes afterwards

When the owner ends autonomous mode, Claude Code specifies and reviews, Cursor implements, and the owner approves merges, as recorded in `docs/agents/COLLABORATION.md`.

# Claude Code as sole engineering agent — 2026-12-20

The owner authorized this operating model on 2026-12-20. It lasts until the owner ends it. It supersedes the 2026-12-19 model in [COLLABORATION.md](COLLABORATION.md) and the [temporary autonomous Cursor mode](AUTONOMOUS_MODE_2026-12-19.md).

## What changes

- Claude Code is the only active engineering agent. It owns architecture and specifications, implementation, bug fixes and technical debt, code and security review, automated tests, GitHub issues, pull requests, validated squash merges, documentation and release preparation.
- Claude Code records assignment blocks with `scripts/worktrees/assign.py` for its own issues and uses `manage.py` worktrees as before.
- For this development cycle the owner waived the requirement for an independent coding-agent review. Claude Code performs a rigorous self-review and security validation instead. A self-review is never described as an independent review.
- Routine intermediate approvals are not requested.

## What stays mandatory

- Protected `main`, the `api`, `web` and `quality` required checks, squash merges only, no bypass, no force pushes, no direct pushes.
- No weakening of security controls or tests, no candidate code execution, no paid infrastructure, no change of repository visibility or license, no unapproved major architectural change, no destructive tests against real user data.
- Every commit and squash body ends with `Agent: claude-code`, `Issue: #N`, `Session: <uuid>` and `Co-authored-by: Claude Code <claude-code@skillforge.local>`. Pull request titles include `[Claude Code]`. Historical Cursor attribution is preserved.
- A genuine security, legal or business decision is recorded as a blocker on its issue for the owner, and other work continues.

## Inactive agents

Cursor, Codex, Gemini CLI and Copilot keep their configuration (`.cursor/`, `.codex/`, `GEMINI.md`, `.github/copilot-instructions.md`, `.agents/skills/`) for later use. They receive no work.

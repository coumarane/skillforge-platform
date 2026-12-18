# ADR 0013: Specification-driven development without Spec Kit initialization

- Status: Accepted
- Date: 2026-12-18
- Deciders: Collaboration foundation
- Sources checked: 2026-12-18, [Spec Kit](https://github.github.io/spec-kit/), [integrations](https://github.github.com/spec-kit/integrations/), [agentic SDD](https://github.github.com/spec-kit/reference/agentic-sdd.html)

## Context

SkillForge already has an authoritative requirements specification, backlog, roadmap, API design, and ADRs. Several coding agents will share the repository. GitHub Spec Kit is a candidate way to drive feature work through specify, plan, tasks, implement, and converge commands.

Spec Kit documents integrations for Cursor (`cursor-agent`), Claude Code (`claude`), and Codex CLI (`codex`), plus Copilot, Gemini, a `generic` integration, and others. `specify init` writes agent command files and a constitution into the repository. The command names have changed over time (`/speckit.specify` versus older `/specify`, and different prefixes per agent).

Installing it now would create a second principles document beside `AGENTS.md`, a second task list beside GitHub Issues, and agent-specific copies that this foundation is trying to avoid. The owner has not approved initializing external tooling.

## Decision

Do not install or initialize Spec Kit until the owner approves that action.

Until then, feature work that needs a specification uses this layout:

```text
specs/NNN-feature-name/
  spec.md
  plan.md
  tasks.md
```

Templates live in `.agents/templates/feature/`. `NNN` is a zero-padded sequence in `specs/`, not a GitHub issue number. Each task row in `tasks.md` names the GitHub issue that owns it. `tasks.md` has no status column and no checkboxes. GitHub Issues are the only status board.

A spec does not override `docs/product/SOFTWARE_REQUIREMENTS_SPECIFICATION.md` or an accepted ADR. If a spec changes product behavior, update those documents in the same change.

Revisit Spec Kit only with a superseding ADR after a trial that shows it will not fork the constitution, the issue board, or the agent instruction files.

## Consequences

- Agents share one spec shape that matches Spec Kit's artifact names closely enough to adopt later.
- Parallel features stay isolated by issue, branch, and worktree, as in `docs/agents/WORKFLOW.md`.
- There is no `/speckit.*` command in this repository yet.
- Maintenance stays on documents we already review. Spec Kit's upstream command churn is not a dependency.

## Alternatives considered

- **Initialize Spec Kit now.** Rejected until approved. It copies workflow files per agent and adds a constitution that would compete with `AGENTS.md`.
- **Keep all feature detail only in GitHub Issues.** Issues remain the status and ownership record, but a multi-agent feature still needs a reviewable spec, plan, and contract in git.
- **Adopt a different SDD CLI.** Same installation gate. No second tool is selected here.

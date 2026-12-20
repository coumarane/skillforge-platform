# Agent collaboration

The repository and GitHub are the shared state. An agent must be able to continue a task from files, commits, issues, and pull requests without another agent's conversation.

Three modes are supported. There is no orchestrator that assigns work to agents.

| Mode | What happens |
| --- | --- |
| Sequential | One agent implements an issue. Another agent reviews it or continues from the handover. |
| Parallel | Several agents implement different issues. Each uses its own branch and worktree. |
| Review | An agent that did not write the change checks it against the spec, tests, and security requirements. |

A future ADR is required before any centralized multi-agent orchestrator is introduced.

## Operating model

**Current (2026-12-20):** Claude Code is the sole active engineering agent until the owner ends it; see [SOLE_AGENT_MODE_2026-12-20.md](SOLE_AGENT_MODE_2026-12-20.md). The table below is the 2026-12-19 model, kept for when several agents are active again.

Approved by the owner on 2026-12-19. It assigns responsibilities; it is not an orchestrator, and GitHub Issues remain the task status.

| Role | Who | Responsible for |
| --- | --- | --- |
| Principal architect and technical lead | Claude Code | Product requirements and specifications, architecture and ADRs, issue creation and refinement, backlog priority, dependency analysis, implementation planning, code review, security review, acceptance validation, release readiness |
| Primary implementation agent | Cursor | Features, bug fixes, refactoring, database migrations, infrastructure, automated tests, implementation documentation, pull request preparation, resolving review findings |
| Project owner | Human (`coumarane`) | Architectural approval, business decisions, priorities, security-sensitive approvals, assignment blocks, merge approval, release authorization |

Only Claude Code and Cursor are active this cycle. Codex, Gemini CLI and Copilot keep their repository configuration (`.codex/`, `GEMINI.md`, `.github/copilot-instructions.md`) for later use and receive no tasks.

Implementation and review are always different agents: Cursor implements, Claude Code reviews. Claude Code writes the specification an issue needs before Cursor starts it; Cursor does not change a shared contract or ADR on its own, but raises it on the issue. The order of work and the specification tasks are in `docs/project/PHASE1_IMPLEMENTATION_PLAN.md`.

## Temporary autonomous mode

On 2026-12-19 the owner authorized a temporary exception: Cursor may specify and implement, and may squash-merge validated pull requests. Independent Claude Code review is deferred. The exception is recorded in [AUTONOMOUS_MODE_2026-12-19.md](AUTONOMOUS_MODE_2026-12-19.md). It was superseded on 2026-12-20 by the sole-agent model.

## Task discovery

Ready work is a GitHub Issue that has acceptance criteria, no implementation owner, and dependencies that are already merged or explicitly unblocked. The backlog document explains product priority. It does not assign the next agent.

## Task assignment and ownership

Every task has one GitHub Issue. The issue number is the task id.

An issue has one active implementation owner, recorded as the GitHub assignee. The agent identity is written on the issue when work starts: tool name and operator, for example `cursor / coumarane`.

An agent starts only the issue explicitly assigned to its human operator and its unique agent-session UUID. The human records one approved assignment block in the issue body, as specified in `docs/agents/WORKFLOW.md`. `check-ownership.sh` verifies the repository, open issue, exact assignee, designated agent and session. A machine-local atomic reservation prevents duplicate issue worktrees. It never writes to GitHub.

The assignment block is authorization, not a distributed lock. The human must serialize assignments across machines and ensure the prior session stopped before reassignment. Comments and read-then-write updates are not atomic claims. Offline ownership cannot be verified: agents pause implementation and do not create or remove worktrees. Local reservations are not a second task-status board.

The human assigns the issue. Agents do not reassign issues on their own.

## Dependencies

Dependencies are other issue numbers, listed on the issue and, when a spec exists, in `tasks.md`. Do not start dependent work before the dependency is merged, unless the issue explicitly allows a contract-first split.

## Parallel execution and file ownership

Independent issues may proceed together. Each owner works in a dedicated git worktree. See `docs/agents/WORKFLOW.md` for branch names, ports, Compose project names, and databases.

The owner of an issue is the only agent who edits that branch. Shared contracts (`docs/api/API_DESIGN.md`, the database design, and published schemas) are coordinated on the issue before either side changes them. If two issues need the same contract change, one issue owns the contract and the other waits or rebases onto it.

Do not edit files on `main` directly. Do not reuse another agent's worktree.

## Conflict prevention

- One owner, one branch, one worktree.
- Rebase onto `main` in small steps. Do not force-push unless the owner asks.
- `tasks.md` lists work. It does not store status. GitHub is the status.
- `docs/project/PROJECT_STATUS.md` is not a lock.

## Cross-agent review

The reviewer is never the implementation owner; under the 2026-12-19 model the reviewer is Claude Code. Under the 2026-12-20 sole-agent model the independent review is waived and Claude Code self-reviews, labelled as self-review. Changes touching authentication, authorization, invitations, evaluation, tenant isolation, migrations, or execution also get the `security-audit` skill. Review uses the `review-code` skill and the pull request template. The reviewer records the result on the pull request.

## Escalation

Escalate on the issue, and stop the change, when:

- an accepted ADR would have to be contradicted
- a security checklist item is unclear
- tenant isolation or the scoring trust boundary is in doubt
- a destructive migration, production action, or paid cloud resource is required
- two owners disagree about a shared contract

A human decides those cases. Agents do not merge them.

## Human approval gates

Human approval is required before:

- merging to `main`
- security-sensitive behavior changes
- production deployment
- destructive data or infrastructure operations
- a new or superseding ADR
- enabling code execution
- installing Spec Kit or changing GitHub administration
- provisioning paid cloud resources
- pushing, unless the owner already asked

## Handover

Use `.agents/templates/handover.md`. Post it on the issue or pull request. Include the branch and the commit SHA that was actually checked. After a handover, the previous owner stops editing that branch unless the issue says they still own it.

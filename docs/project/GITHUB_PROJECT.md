# GitHub Project recommendation

Status: prepared locally. Not created on the remote. Applying this changes GitHub settings and waits for the owner's approval.

Project name: **SkillForge Engineering**.

## Columns

Backlog, Ready, In Progress, Blocked, In Review, Done.

An issue moves to In Progress only when it has one implementation owner. In Review means a pull request is open. Done means the pull request is merged. Do not use a second board for the same issues.

## Fields

| Field | Values |
| --- | --- |
| Assigned agent | Free text. The tool name plus a stable operator label, for example `cursor / coumarane`. |
| Reviewer | The independent reviewer. The implementation owner is not the reviewer for security-sensitive changes. |
| Priority | `P0`, `P1`, `P2`, `P3` |
| Component | `identity`, `organizations`, `candidates`, `challenges`, `assessments`, `invitations`, `submissions`, `evaluation`, `workspaces`, `reporting`, `notifications`, `audit`, `administration`, `web`, `docs` |
| Phase | `0`, `1`, `2`, `3`, `4` matching `docs/product/IMPLEMENTATION_ROADMAP.md` |
| Complexity | `S`, `M`, `L` |
| Dependencies | Issue references, not free-form status |

## Labels to create with the board

`feature`, `bug`, `adr`, `security`, `tech-debt`, `research`, plus component and phase labels. Do not create them until repository administration is approved.

Issue forms in `.github/ISSUE_TEMPLATE/` and the pull request template are already in the tree. They take effect on the next push. They do not create the project.

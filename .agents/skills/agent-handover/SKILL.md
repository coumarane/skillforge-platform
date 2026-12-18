---
name: agent-handover
description: Hand a task to another agent or back to the owner. Use when you stop before the issue is merged, or when ownership changes.
---

# Hand a task to another agent or back to the owner.

## Purpose

Hand a task to another agent or back to the owner.

## Preconditions

- The work is on a branch with a commit SHA.
- The GitHub issue number is known.

## Required context

`.agents/templates/handover.md`, `git status`, and `git rev-parse HEAD`.

## Execution procedure

1. Commit or clearly list uncommitted files. Do not leave the next owner guessing.
2. Fill every field in the handover template with actual commands and results.
3. Post the handover on the issue or pull request.
4. Stop editing the branch after the handover unless the issue says you still own it.
5. Do not store the handover only in conversation.

## Validation requirements

The SHA in the handover matches `git rev-parse HEAD` on that branch.

## Security constraints

Do not include tokens, cookies, or candidate submission contents in the handover.

## Expected output

The handover comment on the issue or pull request.

## Completion criteria

A different agent can continue from the repository and that comment alone.

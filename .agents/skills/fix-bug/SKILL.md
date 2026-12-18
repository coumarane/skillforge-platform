---
name: fix-bug
description: Fix one reported defect. Use when a bug issue describes actual and expected behavior.
---

# Fix one reported defect.

## Purpose

Fix one reported defect.

## Preconditions

- You are the only assignee.
- The defect is reproducible or the issue explains why it is not.

## Required context

The bug issue, the failing test or reproduction, and the module that owns the behavior.

## Execution procedure

1. Add a failing test or a precise reproduction before changing production code, unless the bug is docs-only.
2. Fix the cause. Do not expand into a feature.
3. Re-run the failing check and the nearest regression tests.
4. Note residual risk on the pull request.

## Validation requirements

The new test fails before the fix and passes after it, or the pull request explains why a test cannot be automated yet.

## Security constraints

A bug fix in authorization or scoring still needs server-side enforcement. Do not disable a check to hide the bug.

## Expected output

A fix branch, the regression test, and the pull request.

## Completion criteria

Expected behavior holds and unrelated behavior is unchanged.

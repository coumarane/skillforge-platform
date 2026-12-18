---
name: review-code
description: Review a change you did not write. Use in review mode against an open pull request.
---

# Review a change you did not write.

## Purpose

Review a change you did not write.

## Preconditions

- You are not the implementation owner.
- The pull request names one issue.

## Required context

The pull request diff, the issue, the spec if any, and the security and API documents for the touched area.

## Execution procedure

1. Read the issue acceptance criteria before the diff.
2. Check tenant isolation, server-side authorization, immutable published versions, and the scoring trust boundary when those areas are touched.
3. Confirm tests exist for the risk and that the reported results match the diff.
4. Confirm docs and ADRs moved with behavior changes.
5. Write the findings on the pull request. Do not rewrite the branch unless the owner asks.

## Validation requirements

Re-run a focused test only when the written evidence is missing or inconsistent. Do not invent a pass.

## Security constraints

A review must not weaken RLS, session hashing, or the execution gate. Do not copy secrets from the diff into the review.

## Expected output

A pull request review that states pass, or lists blocking findings.

## Completion criteria

Every acceptance criterion is marked met or unmet, and security-sensitive diffs have an independent conclusion.

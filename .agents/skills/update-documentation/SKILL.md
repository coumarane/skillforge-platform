---
name: update-documentation
description: Update docs so they match behavior and decisions. Use when behavior, a contract, or an ADR changes, or when a docs issue is assigned.
---

# Update docs so they match behavior and decisions.

## Purpose

Update docs so they match behavior and decisions.

## Preconditions

- The source of truth for the change is identified.
- You are not creating a second roadmap or status board.

## Required context

The document you are editing and the code or ADR it describes.

## Execution procedure

1. Edit the authoritative document instead of copying it into a new file.
2. Keep proposed defaults labeled as proposed.
3. Add an ADR for a significant technical choice. Do not bury it in a README.
4. Check relative links with `scripts/ci/check-doc-links.py`.
5. Do not describe unverified work as complete.

## Validation requirements

The doc link check passes. A behavior change also has the code and tests that justify the wording.

## Security constraints

Do not include secrets, real candidate data, or exploit procedures.

## Expected output

The updated document and, when needed, a new ADR.

## Completion criteria

A reader can find one answer for the question, in the document `AGENTS.md` points to.

---
name: prepare-release
description: Prepare a release record without publishing unless asked. Use when the owner asks for a release or a version bump.
---

# Prepare a release record without publishing unless asked.

## Purpose

Prepare a release record without publishing unless asked.

## Preconditions

- The owner asked for the release work.
- The license is still unset, so do not add a LICENSE file.
- Required CI on the release commit is understood.

## Required context

`CHANGELOG.md`, `docs/project/PROJECT_STATUS.md`, and the merged issues since the previous version.

## Execution procedure

1. List user-visible changes from merged pull requests, not from chat.
2. Update `CHANGELOG.md` with those changes.
3. Do not tag, publish, or deploy unless the owner explicitly asks for that step.
4. Record known limitations and the execution-gate state.
5. Hand over the commit SHA.

## Validation requirements

Cite the commits included. Do not claim checks passed unless you ran them or CI did.

## Security constraints

No secrets in release notes. No production deploy. No paid infrastructure.

## Expected output

A changelog update and a pull request. A tag only if the owner asked.

## Completion criteria

The changelog matches merged work, and unpublished steps stay unpublished.

---
name: security-audit
description: Audit a change or area for tenant and candidate safety. Use before merging security-sensitive work, or when a security-finding issue is open.
---

# Audit a change or area for tenant and candidate safety.

## Purpose

Audit a change or area for tenant and candidate safety.

## Preconditions

- The scope is a pull request or a named component.
- You are not the author when this audit gates a merge.

## Required context

`docs/security/SECURITY_ARCHITECTURE.md`, `docs/security/THREAT_MODEL.md`, and the diff or component under review.

## Execution procedure

1. Map the change to a threat in the threat model.
2. Check session scope, RLS, cross-tenant 404s, hashed tokens, and candidate projections.
3. Confirm execution remains disabled unless the checklist is explicitly approved.
4. Update the threat model if the change adds or retires a control.
5. File findings as GitHub issues. Do not include exploit procedures.

## Validation requirements

Cite the file and control that was inspected. Do not report a pass for code you did not read.

## Security constraints

Do not request or print secrets. Do not connect to production. Advisory AI output cannot become an official score.

## Expected output

A review comment or security issue with impact and affected control.

## Completion criteria

Each in-scope control is accepted or filed. The execution gate is unchanged unless an approved checklist item moved.

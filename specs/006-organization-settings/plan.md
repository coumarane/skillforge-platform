# Plan: 006-organization-settings

- Spec: `specs/006-organization-settings/spec.md`
- Issue: #16, #18, #206

## Approach

Typed PATCH on existing organization columns. Legal hold stays on the candidate row.

## Files

The implementing issue updates the module package, tests, `docs/api/API_DESIGN.md` and `docs/architecture/DATABASE_DESIGN.md` when those surfaces change.

## Risks

Tenant isolation, authorization, and audit redaction. `#12` and `#53` stay unmerged until independent review.

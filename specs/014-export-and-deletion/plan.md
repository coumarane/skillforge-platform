# Plan: 014-export-and-deletion

- Spec: `specs/014-export-and-deletion/spec.md`
- Issue: #52, #53

## Approach

Scoped export. Asynchronous idempotent deletion with legal hold.

## Files

The implementing issue updates the module package, tests, `docs/api/API_DESIGN.md` and `docs/architecture/DATABASE_DESIGN.md` when those surfaces change.

## Risks

Tenant isolation, authorization, and audit redaction. `#12` and `#53` stay unmerged until independent review.

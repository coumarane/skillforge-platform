# Plan: 007-candidates-and-positions

- Spec: `specs/007-candidates-and-positions/spec.md`
- Issue: #28, #31

## Approach

New candidates package, forced RLS, closed status transitions.

## Files

The implementing issue updates the module package, tests, `docs/api/API_DESIGN.md` and `docs/architecture/DATABASE_DESIGN.md` when those surfaces change.

## Risks

Tenant isolation, authorization, and audit redaction. `#12` and `#53` stay unmerged until independent review.

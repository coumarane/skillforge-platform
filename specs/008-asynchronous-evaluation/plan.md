# Plan: 008-asynchronous-evaluation

- Spec: `specs/008-asynchronous-evaluation/spec.md`
- Issue: #37, #45, #46, #58

## Approach

Submit writes the outbox. The worker scores. Duplicate delivery does not add scores.

## Files

The implementing issue updates the module package, tests, `docs/api/API_DESIGN.md` and `docs/architecture/DATABASE_DESIGN.md` when those surfaces change.

## Risks

Tenant isolation, authorization, and audit redaction. `#12` and `#53` stay unmerged until independent review.

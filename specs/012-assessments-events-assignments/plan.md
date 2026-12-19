# Plan: 012-assessments-events-assignments

- Spec: `specs/012-assessments-events-assignments/spec.md`
- Issue: #32, #33, #34, #39, #40, #41, #57

## Approach

Templates attach published versions. Events use server windows. Assignments are candidate-scoped.

## Files

The implementing issue updates the module package, tests, `docs/api/API_DESIGN.md` and `docs/architecture/DATABASE_DESIGN.md` when those surfaces change.

## Risks

Tenant isolation, authorization, and audit redaction. `#12` and `#53` stay unmerged until independent review.

# Plan: 013-reports

- Spec: `specs/013-reports/spec.md`
- Issue: #47, #48, #49, #50, #59, #204, #205

## Approach

Draft then publish. CSV and grouping read the published snapshot.

## Files

The implementing issue updates the module package, tests, `docs/api/API_DESIGN.md` and `docs/architecture/DATABASE_DESIGN.md` when those surfaces change.

## Risks

Tenant isolation, authorization, and audit redaction. `#12` and `#53` stay unmerged until independent review.

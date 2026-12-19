# Plan: 005-rate-limits

- Spec: `specs/005-rate-limits/spec.md`
- Issue: #13

## Approach

Valkey counters on the public auth and redeem routes. Fail closed if Valkey is down.

## Files

The implementing issue updates the module package, tests, `docs/api/API_DESIGN.md` and `docs/architecture/DATABASE_DESIGN.md` when those surfaces change.

## Risks

Tenant isolation, authorization, and audit redaction. `#12` and `#53` stay unmerged until independent review.

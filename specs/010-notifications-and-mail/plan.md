# Plan: 010-notifications-and-mail

- Spec: `specs/010-notifications-and-mail/spec.md`
- Issue: #29, #54, #206

## Approach

Outbox mail through a notification port. Local sink is Mailpit.

## Files

The implementing issue updates the module package, tests, `docs/api/API_DESIGN.md` and `docs/architecture/DATABASE_DESIGN.md` when those surfaces change.

## Risks

Tenant isolation, authorization, and audit redaction. `#12` and `#53` stay unmerged until independent review.

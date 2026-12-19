# Plan: audit trail integrity and read API

- Spec: `specs/003-audit-trail-integrity/spec.md`
- Issue: #51

## Approach

A new `audit` package (S1 layout): `actions.py` (the registry), `service.py` (`audit()`, which now calls `skillforge_append_audit`, and `verify()`), `api.py` (list and verify routes), `cli.py` hook. Existing callers of `services.audit` switch to `audit.service.audit` with registered actions. A migration adds the columns, head table, function and triggers, and backfills `seq`.

## Files

`apps/api/src/skillforge/audit/`, every `audit(` call site, one migration, `tests/integration/test_audit.py`, `test_authorization_matrix.py` probes, `docs/api/API_DESIGN.md`, `docs/architecture/DATABASE_DESIGN.md`, `docs/security/THREAT_MODEL.md`.

## Risks

- Lock contention on a busy organization's head row: audit writes are short; acceptable in Phase 1 volume.
- Backfill on an existing trail: version 1 rows are re-sequenced but not re-hashed.

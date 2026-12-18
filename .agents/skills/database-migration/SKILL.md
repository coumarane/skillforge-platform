---
name: database-migration
description: Change the schema through Alembic. Use when a task adds or alters tables, policies, or grants.
---

# Change the schema through Alembic.

## Purpose

Change the schema through Alembic.

## Preconditions

- The data change is described in `docs/architecture/DATABASE_DESIGN.md` or you are updating that document in the same change.
- You are the issue owner.

## Required context

`docs/architecture/DATABASE_DESIGN.md`, `.cursor/rules/database-migrations.mdc`, and the current Alembic head.

## Execution procedure

1. Add one Alembic revision for the logical change.
2. Enable and force row-level security in the same change for a tenant-owned table.
3. Keep the migration role and the application role distinct. The application role does not bypass RLS.
4. Extend the migration test or the API suite so upgrade runs.
5. Do not call `create_all()` as a substitute for the revision.

## Validation requirements

Run `SKILLFORGE_TEST_DATABASE=container uv run --locked pytest tests/integration` from `apps/api`. This creates disposable PostgreSQL and validates Alembic upgrade. Never supply an ordinary development/production database to the test suite.

## Security constraints

Do not put secrets in the migration. Do not grant the application role update or delete on audit or erasure tables.

## Expected output

A revision, an updated database design, and a green migration test.

## Completion criteria

The schema, RLS policies, and the design document describe the same tables.

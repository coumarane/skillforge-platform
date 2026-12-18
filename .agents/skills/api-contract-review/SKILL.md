---
name: api-contract-review
description: Review an HTTP contract change. Use when routes, status codes, or payload fields change.
---

# Review an HTTP contract change.

## Purpose

Review an HTTP contract change.

## Preconditions

- The API design document is in the diff or the change has no contract effect.
- You can read the route handlers and the tests.

## Required context

`docs/api/API_DESIGN.md` and the issue acceptance criteria.

## Execution procedure

1. Compare the handlers with the API design.
2. Check problem types, idempotency, and authentication expectations.
3. Confirm candidate payloads still omit answer keys and hidden tests.
4. Update the design document in the same change when the contract changes.
5. Note compatibility for existing clients on the pull request.

## Validation requirements

API tests covering the changed operation, including an authorization or tenancy case when data access changed.

## Security constraints

Cross-tenant reads stay 404. CSRF remains required for cookie-authenticated mutations except the documented exemptions.

## Expected output

An aligned design document and a review or pull request note on compatibility.

## Completion criteria

The documented contract and the code agree.

# Spec: prototype verification and authorization rescope

- Spec id: `specs/009-prototype-verification`
- Issues: #23, #35, #36, #47, #61; #63 is already closed
- Phase: 1
- Status of this document: approved 2026-12-19. Task status lives on the GitHub issues.
- ADRs: 0004, 0006

## Outcome

Issues that already have prototype behavior are verified against their acceptance criteria. Only the missing gaps are implemented. #61 extends the authorization matrix to routes added after #10.

## Functional requirements

- #23: published instruction bodies cannot be updated; a new version can be drafted; add the review step.
- #35: snapshot stores version ids, weights, criteria, duration and content hashes; stale draft version returns 409.
- #36: deadline equals start plus duration plus accommodation; client deadline is ignored. A later accommodation on an open attempt extends `serverDeadlineAt` immediately.
- #47: publish returns 409 while a mandatory manual criterion is unscored; candidate sees only their published report; report text states a person decides employment outcomes; add draft state if missing.
- #61: CI fails if a new route omits an authorization test. Cover routes added after #10 and the exam shell.

## Technical design

Each issue starts with a verification note in the pull request: criterion, existing test or new test, pass or gap. Gaps are filled in the same issue. No rewrite of a passing prototype path.

## API contract

No new contract beyond the issue criteria and S1. Publish and review routes stay as `docs/api/API_DESIGN.md`.

## Data model

Use existing immutability triggers and snapshot columns. Add a column only when verification proves it is missing.

## Security and tenant isolation

Published versions stay immutable. Candidate report reads stay self-scoped. Auditor still cannot fetch submission bodies.

## Error handling

409 for publish gate, stale draft, and late submit. 404 for foreign ids.

## Acceptance criteria

The issue bodies remain authoritative. Each pull request records verification evidence before claiming a gap fill.

## Automated testing

Reuse existing flow tests. Add a failing test for each proven gap. #61 extends `test_authorization.py` and the integration matrix.

## Dependencies

#20 for #23; #34 for #35; #35 for #36; #46 for #47; #58 for #61.

## Operational considerations

#63 remains closed. Do not reopen it unless a scanning criterion regresses.

## Out of scope

New product features that are not listed as gaps.

# ADR 0010: Evaluation engine extensibility

- Status: Accepted
- Date: 2026-12-17
- Deciders: Phase 0 architecture baseline

## Context

Challenge types span multiple choice, rubrics, unit tests, Kubernetes checks, and policy-as-code. Encoding that as conditionals in the attempt service will fail as soon as the third type arrives. Official scores also have a trust problem: candidate-controlled code will try to print a perfect score.

## Decision

Scoring goes through a strategy registry. A strategy validates its configuration and returns a score plus evidence. The orchestrator owns timeouts, leases, persistence, and the rollup. The attempt service does not branch on challenge type.

Phase 1 strategies are `exact_match`, `multi_match`, and `manual_rubric`.

Later strategies register beside them. A practical strategy runs in the trusted plane. It does not import candidate code into the API process.

An official score is the latest succeeded official evaluation row, or the latest manual review for a manual criterion. Advisory results cannot set that score. ADR 0012 covers AI.

Hidden-test evidence shown to candidates is limited to pass and fail counts unless the author marks messages public.

## Consequences

- New challenge types ship as a registry entry, a schema, and a strategy, with tests.
- The orchestrator stays small and is the place for timeout and idempotency tests.
- Authors must pick a strategy the type allows. Publish-time validation enforces that.

## Alternatives considered

- One evaluator class with a match statement on type. Rejected by the product requirement and by maintenance cost.
- Trusting a `grade.sh` inside the candidate workspace. Rejected. That script is untrusted input.

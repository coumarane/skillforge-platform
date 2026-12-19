# Plan: challenge type registry and scoring strategy registry

- Spec: `specs/002-challenge-types-and-scoring-strategies/spec.md`
- Issues: #19, #42

## Approach

#19 first: the type registry, models and publish-time validation, and `create_challenge` without type branches. Then #42: the strategy registry, the orchestrator with idempotent claims, timeout and retry rows, and the migration. #43 and #44 then move `exact_match`, `multi_match` and `manual_rubric` behind it without changing scores. #45 moves the orchestrator call from submit to the worker (S8).

## Files

`apps/api/src/skillforge/challenges/`, `apps/api/src/skillforge/evaluation/`, `logic.py`, `services.py` (code moves out), one migration (#42), tests per type and strategy, `docs/architecture/DATABASE_DESIGN.md`, `docs/adr/0010` (no change expected).

## Risks

- Score drift while moving strategies: the existing flow tests pin today's scores.
- Answer-key leakage through a new field: projections are allowlists, and the sentinel test covers every type.

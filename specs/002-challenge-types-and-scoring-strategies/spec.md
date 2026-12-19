# Spec: challenge type registry and scoring strategy registry

- Spec id: `specs/002-challenge-types-and-scoring-strategies`
- Issues: #19 (E4-01), #42 (E7-01); used by #20, #21, #22, #43, #44, #45, #46
- Phase: 1
- Backlog ids: E4-01, E7-01
- Requirements: FR-CHAL-017, FR-CHAL-018, FR-EVAL-001 to FR-EVAL-007; ADR 0010; ADR 0006 (retained by the owner on 2026-12-19)
- Status of this document: approved 2026-12-19. Task status lives on the GitHub issues.

## Outcome

Adding a Phase 1 challenge type or scoring strategy means adding one registry entry with its models and tests. The challenge, attempt and evaluation services never branch on a type or strategy key.

## Decisions

1. **Two registries, both in code.** `challenges/types/` holds a `ChallengeType` per type key; `evaluation/strategies/` holds a `Strategy` per strategy key. Each registry is a dict built at import from explicit registrations; an unknown key is a 422 `urn:skillforge:problem:validation`, never a fallthrough.
2. **A type declares** (FR-CHAL-017):
   - `key`, `version`;
   - `config_model`: the author's Pydantic model, including confidential fields;
   - `public_model`: the candidate projection, built field by field from the config, never by deleting known secret keys;
   - `submission_model`: what a candidate draft may contain;
   - `allowed_strategies` and `default_criteria(config)`: the criteria created on save;
   - `needs_workspace`.
   Phase 1 registers `single_choice`, `multiple_choice`, `true_false`, `free_text` and `scenario`. Workspace types stay unregistered until Phase 2; creating one is a 422 while `execution_enabled` is false.
3. **A strategy declares** `key`, `version`, `config_model` (criterion configuration), `official` (false for `ai_advisory`), `timeout_seconds`, and `evaluate(submission, config, maximum) -> Result(score, evidence)`. It is a pure function: no database, network or clock. Evidence is a Pydantic model per strategy, so an answer key cannot be serialized into it by accident. Phase 1: `exact_match`, `multi_match` (all-or-nothing and partial credit, FR-EVAL-004), `manual_rubric` (no `evaluate`; completed by a `manual_reviews` row).
4. **Publish-time validation** (ADR 0010 consequence): publishing a version validates the config against the type's `config_model`, each criterion's strategy against `allowed_strategies` and the strategy's `config_model`, and that weights are positive. A version that was valid when published stays valid: the registry is versioned by `type.version` and `strategy.version`, recorded on the version and on each evaluation row.
5. **The orchestrator** (`evaluation/service.py`) is the only caller of `evaluate`. Per (attempt item, criterion) it:
   - claims work idempotently: a unique key `(attempt_item_id, criterion_id, attempt_number)` and `state` `queued → running`;
   - enforces `timeout_seconds` and records `timed_out` (FR-EVAL-006);
   - writes one `evaluations` row per run with strategy key and version, score, maximum, timestamps and evidence (FR-EVAL-005);
   - retries explicitly as a new row with `attempt_number + 1`, keeping the earlier rows (FR-EVAL-007).
   It runs in the Celery worker from the outbox, per ADR 0006. Retry limits, backoff and failure states are S8, specified with #45.
6. **The official score** of a criterion is the latest `succeeded` official evaluation, or the latest manual review for `manual_rubric`. Advisory rows never count (ADR 0012).
7. **The candidate projection** comes only from `public_model`. A registry-wide test builds each type's example config with every confidential field set to a sentinel and asserts the sentinel never appears in the public projection or in any strategy's evidence.

## Acceptance criteria

- `services.create_challenge` and `services.evaluate_attempt` (or their replacements in the module packages) contain no comparison against a type or strategy key; a test inspects the source for `type_key ==`, `strategy_key ==` and `in {…}` checks on those names.
- An unknown type key or strategy key is 422 with `errors[]` naming the field.
- Adding a fixture type and strategy inside a test registers and scores an item without editing the attempt or evaluation services (E4-01 criterion).
- The sentinel test of decision 7 passes for every registered type and strategy.
- Each evaluation row records strategy key and version, score, maximum, state, timestamps and evidence; a timed-out evaluation records `timed_out`; a retry adds a row and keeps the previous one.
- Scores for existing single-choice and multiple-choice items are unchanged (the current `test_flow.py` expectations still pass).
- Publish refuses a version whose config or criteria fail validation, with 422 and field pointers.

## API contract

No new routes. `POST /challenges` and `PATCH /challenge-versions/{id}` validate `configuration` with the type's `config_model` (S1 rules). Validation problems point into `/configuration/...`.

## Data model

Cite `docs/architecture/DATABASE_DESIGN.md`; one migration in #42.

- `challenge_versions`: add `type_version text NOT NULL DEFAULT '1'`.
- `evaluations`: add `attempt_number int NOT NULL DEFAULT 1` and a unique index on `(attempt_item_id, criterion_id, attempt_number)`; `started_at timestamptz`. Existing rows get `attempt_number = 1`.
- No change to RLS.

## Code layout

Per S1: `skillforge/challenges/types/{__init__,registry,single_choice,…}.py`, `skillforge/evaluation/strategies/{__init__,registry,exact_match,multi_match,manual_rubric}.py`, `skillforge/evaluation/service.py`. `logic.CHALLENGE_TYPES`, `STRATEGY_VERSIONS`, `score_exact` and `score_multi` move into these modules; `logic.py` keeps only package and workspace helpers until Phase 2.

## Out of scope

Asynchronous scheduling, retries and failure handling (S8, #45), the editor (#56), assets (#24), Phase 2 practical strategies, AI advisory beyond keeping it non-official.

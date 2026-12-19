# Spec: asynchronous evaluation

- Spec id: `specs/008-asynchronous-evaluation`
- Issues: #37, #45, #46, #58
- Phase: 1
- Requirements: FR-EVAL-005 to FR-EVAL-007, FR-WORK-005, FR-WORK-006; ADR 0006 retained 2026-12-19
- Status of this document: approved 2026-12-19 within ADR 0006. Task status lives on the GitHub issues.
- ADRs: 0006, 0010, 0012

## Outcome

Submit commits the attempt and an outbox row. Scoring runs only in the worker. A replayed submit returns the first result. Killing the worker after commit still evaluates once the worker returns.

## Functional requirements

- The request path does not compute official scores.
- Submit is idempotent when `Idempotency-Key` is present (#68 already stores keys).
- Submit after the server deadline is 409 and expires an open attempt.
- Retry, timeout and dead-letter states live on evaluation rows.

## Technical design

1. `#37` moves evaluation off the submit transaction: submit writes `submitted`, final submissions, and `outbox_messages(event_type=attempt.submitted)`. The HTTP response is 200 with attempt state `submitted` or `evaluating`.
2. The dispatcher publishes to Celery. The worker loads ids, sets tenant context, and calls the S7 orchestrator.
3. Handler idempotency: a succeeded evaluation for `(attempt_item_id, criterion_id, attempt_number)` is not scored again. Duplicate outbox delivery does not add scores.
4. After 5 failed publishes or handler crashes, the evaluation or outbox row becomes `failed` and the attempt stays `evaluating` until an operator retries. No infinite retry.
5. `#46` rolls up official criterion scores by weight. An unscored mandatory manual criterion leaves the total incomplete, not zero.
6. `#58` polls `GET /attempts/{id}` and treats `submitted`/`evaluating` as waiting, not as a missing score of zero.

## API contract

`POST /attempts/{id}:submit` returns the attempt without official scores that the worker has not written. `GET /attempts/{id}` for staff may include scores when present. Candidate view never includes evidence that contains an answer key.

## Data model

Use existing `outbox_messages` and `evaluations`. `#45` may add `dead_lettered_at` on outbox rows if `attempts` is not enough to express poison state.

## Security and tenant isolation

Workers set organization id from the outbox payload. They do not trust a client header. Official scores never come from the candidate process.

## Error handling

409 deadline or illegal state. 422 validation. Replay returns the first submit body.

## Acceptance criteria

- Double submit with the same idempotency key returns the original result.
- Submit after deadline returns 409.
- Killing the worker after commit still yields one evaluation after restart.
- Duplicate delivery does not double the score.
- Attempt total equals the sum of official weighted scores when every required criterion is scored.

## Automated testing

Integration tests for outbox commit, worker kill/restart, duplicate delivery, idempotent submit, and rollup.

## Dependencies

#35, #42, #43, #44 as listed on the issues. S7 registry must exist before #45.

## Operational considerations

Beat remains one replica. Local compose already runs Valkey. Execution stays disabled.

## Out of scope

Practical strategies, AI advisory scoring.

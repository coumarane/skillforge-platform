# Evaluation engine design

| | |
| --- | --- |
| Status | Phase 0 baseline |
| Version | 0.1.0 |
| Date | 2026-12-17 |

The evaluation engine turns a submitted attempt item into official criterion scores and evidence. It is a registry of strategies plus a small orchestrator. The orchestrator does not know how a Kubernetes rubric or a multiple-choice key works.

## 1. Workflow

```mermaid
sequenceDiagram
  participant API
  participant DB
  participant Outbox
  participant Worker
  participant Strategy
  participant Store as Object storage
  API->>DB: submit attempt and outbox row
  API->>DB: commit
  Outbox->>Worker: evaluation.requested
  Worker->>DB: lease evaluations as running
  loop each criterion
    Worker->>Strategy: evaluate context
    Strategy->>Store: write evidence if large
    Strategy-->>Worker: result
    Worker->>DB: score, state, evidence pointer
  end
  Worker->>DB: roll up totals when all required criteria are terminal
```

Terminal strategy states are `succeeded`, `failed`, and `timed_out`. `failed` means the strategy broke. It is not the same as a candidate score of zero. A zero score is `succeeded` with `score = 0`. The report shows "evaluation error" for `failed` and `timed_out` until a retry succeeds or a reviewer overrides with a manual score.

## 2. Strategy interface

```python
class EvaluationStrategy(Protocol):
    key: str
    version: str

    def validate_config(self, config: dict[str, Any]) -> None: ...

    def evaluate(self, ctx: EvaluationContext) -> EvaluationResult: ...


class EvaluationContext(BaseModel):
    organization_id: UUID
    attempt_id: UUID
    attempt_item_id: UUID
    criterion_id: UUID
    submission: SubmissionView
    criterion_config: dict[str, Any]
    deadline: datetime


class EvaluationResult(BaseModel):
    score: Decimal
    max_score: Decimal
    evidence: dict[str, Any]
    evidence_object_key: str | None = None
```

`SubmissionView` contains the candidate payload and public artifact references. It does not contain a score field. Strategies that need hidden tests receive a `ConfidentialAssets` handle resolved by the worker from the confidential bucket. That handle is not serializable into the candidate API.

Strategies are pure with respect to the official score: the only way to set `official = true` is the orchestrator inserting the row. A strategy return value cannot mark itself official if `advisory` is set. The AI strategy is constructed with `advisory=True` and the orchestrator rejects a result that asks otherwise.

## 3. Phase map

| Strategy key | Phase | Official | Behavior |
| --- | --- | --- | --- |
| `exact_match` | 1 | yes | Compare the submitted option id or boolean to the key |
| `multi_match` | 1 | yes | All-or-nothing or proportional, clamped at 0 |
| `manual_rubric` | 1 | yes, when a human saves | No automatic score |
| `regex_match` | 2 | yes | RE2 or equivalent, timeout, length caps |
| `unit_test` | 2 | yes | Trusted runner, hidden tests outside the candidate workspace |
| `script` | 2 | yes | Trusted script, timeout, no network by default |
| `kubernetes_api` | 3 | yes | Control-plane credentials used only by the worker |
| `terraform_plan` | 3 | yes | Plan JSON checked by rules, not by the candidate's summary |
| `conftest` | 3 | yes | OPA policy from confidential assets |
| `security_scan` | 3 | yes, for the findings it actually measures | Pinned scanner version recorded |
| `code_quality` | 3 | yes, only for configured objective checks | Style opinions that are not deterministic stay manual |
| `ai_advisory` | 4 | no | Narrative and suggested score stored as advisory |

`regex_match` is not in Phase 1 because knowledge items do not need it and a catastrophic expression is an easy bug to ship early. When it arrives, the implementation uses a linear-time engine. Python's `re` module is not acceptable for author-supplied patterns. Pattern length and input length are capped (proposed: 1 KiB pattern, 64 KiB input) and the match runs under a timeout.

## 4. Scoring rules

- Criterion score is between 0 and `max_score` inclusive. The orchestrator rejects out-of-range results and stores `failed`.
- Item score is the weighted sum of official criterion scores divided by the sum of criterion weights, then scaled to the item weight on the template:

```text
criterion_contribution = criterion.score * criterion.weight
item_score = sum(criterion_contribution) * item.weight / sum(criterion.weight)
attempt_total = sum(item_score)
```

Advisory criteria are omitted from the rollup. The template item weight scales the whole item. When every required criterion is scored, `score_total` is that attempt total. An unscored required manual criterion leaves `score_total` null, not zero.

- A required manual criterion with no manual review leaves the attempt `evaluated` only for the automatic portion, and the report aggregate state stays `incomplete`. The attempt state can be `evaluated` while the report is blocked. Those are different gates. The publish service checks mandatory criteria, not only `attempt.state`.
- An interviewer scores each manual criterion separately. The insert stores the reviewer id and time. A second reviewer adds a row. Phase 1 uses the latest submitted manual score as official and keeps the previous row.
- Partial automated failure: succeeded criteria keep their scores. The item is not zeroed because one strategy timed out.
- Retry inserts a new `evaluations` row. The previous row remains. The official score for an automated criterion is the latest `succeeded` official row. A later `failed` retry does not erase the last success.

## 5. Timeouts, leases, and idempotency

| Knob | Proposed default |
| --- | --- |
| Knowledge strategy timeout | 2 seconds |
| Manual strategy | Does not run in the worker |
| Practical strategy timeout | Declared by the strategy, default 60 seconds, hard cap 5 minutes |
| Lease | 2 × timeout |
| Outbox retries | After 5 handler failures the outbox row gets `dead_lettered_at` and the attempt stays `evaluating`. The last error class may be logged; raw stderr is not stored if it might contain secrets |

The worker updates `lease_expires_at` at start. A reconciler selects `running` rows whose lease expired and marks them `timed_out` or requeues if the strategy is marked idempotent. `exact_match` is idempotent. A script strategy must declare idempotency; otherwise the reconciler stores `timed_out` and waits for a human retry.

The outbox handler key is `attempt_id`. Submit commits the attempt and an unpublished `evaluation.requested` row. The worker scores after that commit. A second delivery of `evaluation.requested` sees existing evaluation rows and does not double-score.

## 6. Evidence

Evidence jsonb is for small structured facts: matched option id, missing option ids, test name, pass or fail. Large logs go to the confidential object bucket. Evidence returned to a candidate includes public-test output only. Hidden-test evidence returned to a candidate is a count of passed and failed hidden checks, not the assertion message, unless the author marks messages as public. Proposed default: hidden failure messages are interviewer-only, because assertion text often contains the expected value.

Evidence must not include environment variables, cloud credentials, or the criterion's answer key. Strategies construct the evidence document explicitly. They do not dump `ctx` into jsonb.

Phase 1 objective scoring uses `exact_match` for single-choice and true/false, and `multi_match` for multiple-answer items. All-or-nothing and proportional modes come from the criterion configuration. The candidate client cannot supply an official score: draft fields named `score`, `scoreTotal`, `maxScore` or `trustedResult` are dropped before storage and ignored at evaluation. Staff read criterion score, maximum, strategy key and strategy version from the evaluations route.

## 7. Trusted versus untrusted execution

From Phase 2, two runners exist:

| Runner | Trust | Used for |
| --- | --- | --- |
| Candidate workspace | Untrusted | Editing, public tests, terminal |
| Evaluation job | Trusted | Hidden tests, policies, official scripts |

The evaluation job mounts confidential assets read-only and mounts a copy of the submission. It does not mount the candidate's writable home from the workspace. It does not use the candidate's shell history as an input except where the challenge type is explicitly "command transcript", and that transcript is data, not code the evaluator executes blindly.

If a challenge type needs the candidate's environment state (for example, "the service should be listening"), the provider's `CollectArtifacts` gathers declared files and command outputs using a fixed allowlist in the challenge, executed by the provider as a control-plane action. The candidate does not choose the collection command at runtime.

The engine refuses a strategy result whose only source is a file path inside the submission that the strategy did not itself compute. Unit-test strategies shell out to a pinned test runner image. They do not import candidate code into the worker process. Candidate Python is never loaded into the API or worker interpreter.

## 8. AI assistance

The `ai_advisory` strategy:

- Runs only when the organization flag and the installation flag are both on. Both default off.
- Sends the minimum text required to the configured model endpoint. Hidden tests and other candidates' data are not included in the prompt.
- Stores the suggestion on an evaluation row with `advisory = true` and `official = false`.
- Does not call the score rollup.
- Is absent from the candidate report unless an interviewer copies text into a published comment.
- Records model identifier and prompt template version in evidence so the suggestion is explainable.

The product copy in the interviewer UI calls the panel "Suggestion", never "Score".

This phase does not select a model vendor. The port is `AdvisoryModel.complete(prompt) -> text`. No vendor SDK is wired in Phase 0.

## 9. Versioning and reproducibility

`strategy.version` is a string the strategy author bumps when the score for the same input could change. The evaluation row stores it. Republishing a report after a strategy change requires a new evaluation, and the old rows remain.

Container-based strategies pin the runner image by digest in the evaluation row's evidence. A floating tag is a bug.

## 10. Tests the engine needs

- Exact match awards full points and zero points.
- Proportional multi-match matches the worked example in the challenge engine design.
- A strategy timeout becomes `timed_out` and the lease can be recovered.
- Duplicate outbox delivery does not double the total.
- A manual criterion blocks report publication.
- An advisory row does not change `score_total`.
- Report skill groups sum official criterion scores for each skill declared on the challenge version. The report does not rank candidates.
- Report CSV columns match the published snapshot figures and contain no solution column. Comment text appears only when that official review was included at publish.
- Candidate serializer snapshots do not contain `correctOptionIds`.
- A unit-test strategy, when it exists, is killed if it tries to open the metadata IP, and that test runs in the sandbox suite rather than as a mock.

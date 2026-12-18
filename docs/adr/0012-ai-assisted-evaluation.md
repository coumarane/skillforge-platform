# ADR 0012: AI-assisted evaluation

- Status: Accepted
- Date: 2026-12-17
- Deciders: Phase 0 architecture baseline

## Context

AI can draft feedback on a written answer or a design. It can also invent criteria, leak hidden tests into a prompt, and be mistaken for a hiring decision. The product serves European recruitment and internal assessment. Employment use of AI sits under GDPR automated-decision rules and, depending on how it is used, the EU AI Act. The product requirements say AI remains advisory and a person stays accountable.

No model vendor is selected. No candidate data should leave the installation by default.

## Decision

There is no AI in Phases 1–3.

Phase 4 may add an `ai_advisory` strategy under these rules:

- The installation flag and the organization flag both default to off.
- The strategy writes an evaluation row with `advisory = true` and `official = false`.
- The orchestrator rejects any attempt by that strategy to set the official score.
- The rollup ignores advisory rows.
- Prompts include the candidate's submitted text for that item and the rubric text. They exclude hidden tests, other candidates, and secrets.
- The interviewer UI labels the output as a suggestion.
- Reports do not treat the suggestion as the organization's conclusion.
- Model id and prompt-template version are stored in evidence.
- The model call goes through one port, `AdvisoryModel`. No vendor SDK is part of this ADR.

A hiring rank, an auto-reject, or a "fit score" is out of scope and would need a new ADR that this one does not invite.

## Consequences

- Phase 1 reports are explainable from criteria the organization wrote.
- Enabling AI later does not require a new scoring table. The `advisory` column is in the Phase 1 schema so the rule is structural.
- A customer who needs AI sooner still waits for the human-gate tests. The flag is not a shortcut around them.
- Vendor and data-region choices remain open and block the feature, not the rest of the product.

## Alternatives considered

- AI sets a suggested official score that becomes official after a timeout if the interviewer does nothing. Rejected. Silence is not a review.
- AI in Phase 1 for free-text grading. Rejected. It would make the first release depend on a vendor and a policy decision the owner has not made.
- No schema support until Phase 4. Rejected. Adding the boolean later is easy, but forgetting it and overloading `official` is how the rule gets lost. The column exists now.

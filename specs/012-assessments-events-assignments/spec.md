# Spec: assessment templates, events and assignments

- Spec id: `specs/012-assessments-events-assignments`
- Issues: #32, #33, #34, #39, #40, #41, #57
- Phase: 1
- Requirements: FR-ASMT-001 to FR-ASMT-010
- Status of this document: approved 2026-12-19. Task status lives on the GitHub issues.
- ADRs: 0004

## Outcome

Recruiters build templates from published challenge versions, open asynchronous or live events with a window, assign candidates, and cancel or reschedule without deleting submitted attempts.

## Functional requirements

- Only published versions attach. Weights are greater than 0.
- Event mode is `asynchronous` or `live`. Live records the mode and does not enable observation in Phase 1.
- Start outside the window is rejected.
- One candidate cannot open another assignment id.
- Cancel does not delete submitted attempts.
- Tools and documentation policy freeze in the snapshot.
- Randomize order at start; each snapshot's order stays stable across reload.

## Technical design

New `assessments` package. Template publish freezes items. Event window uses server time. Assignment unique `(event_id, candidate_id)`. `#40` and `#41` write policy and order into the attempt snapshot at start.

## API contract

Routes in `docs/api/API_DESIGN.md` § Assessments. PATCH requires `version`. Cancel and reschedule are colon actions.

## Data model

Existing `assessments`, `assessment_items`, `assessment_events`, `assignments`. Trigger: item version must be published.

## Security and tenant isolation

All rows organization-scoped. Candidate session sees only its assignment. Cross-tenant ids 404.

## Error handling

422 unpublished version or non-positive weight. 409 start outside window or cancelled event. 404 foreign assignment.

## Acceptance criteria

Those listed on issues #32–#34, #39–#41 and #57.

## Automated testing

Integration tests for publish constraint, window, assignment isolation, cancel, policy freeze, and order stability. #57 is verified in a browser.

## Dependencies

#23 for templates. #33 for events. #33 and #29 for assignments.

## Operational considerations

Live mode is a flag only in Phase 1.

## Out of scope

Attempt snapshot internals beyond policy and order (#35), exam shell (#58).

# Spec: report draft, publish, grouping and CSV

- Spec id: `specs/013-reports`
- Issues: #47, #48, #49, #50, #59, #204
- Phase: 1
- Requirements: FR-REP-001 to FR-REP-006, FR-PRIV-007, FR-INT-004, FR-CAND-006, PD-04, PD-07
- Status of this document: approved 2026-12-19. Follow-up notes added 2026-12-20. Task status lives on the GitHub issues.
- ADRs: 0010, 0012

## Outcome

A reviewer publishes a report only when mandatory manual criteria are scored. The candidate sees only their published report. CSV and skill grouping use the published figures. No automatic shortlist is produced. Interviewers can attach follow-up notes to a submitted attempt without changing the official score.

## Functional requirements

- Report states: `draft`, `published`.
- Publish copies scores into `reports.snapshot`.
- Skill grouping uses criterion skills. No composite rank.
- CSV columns match published figures and contain no solution column.
- Completion counts include submitted, expired and cancelled.
- Follow-up notes attach to the attempt, stay separate from criterion scores, and stay off the candidate report unless a later organization setting publishes them. Phase 1 does not publish notes.

## Technical design

`#47` verifies existing publish/read and adds draft if missing. `#48` groups by skill. `#49` emits CSV. `#50` counts template completion. `#59` is the browser flow for rubric and publish. `#204` stores follow-up notes in `attempt_follow_up_notes`.

Report text states that a person decides employment outcomes.

## API contract

`GET /attempts/{id}/report`, `POST /attempts/{id}/report:publish`, `GET /attempts/{id}/report.csv`. Publish 409 `urn:skillforge:problem:manual-score-missing` when required.

`GET /attempts/{id}/notes` requires `assessments.score` or `assessments.monitor`. `POST /attempts/{id}/notes` requires `assessments.score` and body `{ "body" }`. Raw HTML is 422. Candidate sessions receive 403. Cross-tenant ids return 404.

## Data model

Existing `reports` table. Snapshot is immutable after publish in Phase 1.

`attempt_follow_up_notes(id, organization_id, attempt_id, author_user_id, body, created_at)` with forced RLS visible only to staff sessions of that organization.

## Security and tenant isolation

Candidate `reports.read` is own published report only. CSV uses the same authorization. Cross-tenant 404. Follow-up notes are never included in the candidate attempt DTO, report snapshot, or CSV. Audit records `attempt.note_added` without the note body.

## Error handling

409 missing manual score or already published. 404 unpublished report for a candidate. 409 when a note is added before submit. 422 for raw HTML.

## Acceptance criteria

Those listed on issues #47–#50, #59 and #204.

## Automated testing

Integration tests for publish gate, candidate scope, CSV columns, grouping, counts, and follow-up notes. #59 and #204 are verified in a browser.

## Dependencies

#46 for #47. #47 for #48–#50. #44 and #47 for #59. #44 and #59 for #204.

## Operational considerations

PDF and radar charts stay Phase 4.

## Out of scope

Hiring recommendations, AI narrative as official score, publishing interviewer notes to the candidate.

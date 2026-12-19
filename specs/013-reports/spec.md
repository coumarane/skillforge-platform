# Spec: report draft, publish, grouping and CSV

- Spec id: `specs/013-reports`
- Issues: #47, #48, #49, #50, #59
- Phase: 1
- Requirements: FR-REP-001 to FR-REP-006, FR-PRIV-007, PD-04, PD-07
- Status of this document: approved 2026-12-19. Task status lives on the GitHub issues.
- ADRs: 0010, 0012

## Outcome

A reviewer publishes a report only when mandatory manual criteria are scored. The candidate sees only their published report. CSV and skill grouping use the published figures. No automatic shortlist is produced.

## Functional requirements

- Report states: `draft`, `published`.
- Publish copies scores into `reports.snapshot`.
- Skill grouping uses criterion skills. No composite rank.
- CSV columns match published figures and contain no solution column.
- Completion counts include submitted, expired and cancelled.

## Technical design

`#47` verifies existing publish/read and adds draft if missing. `#48` groups by skill. `#49` emits CSV. `#50` counts template completion. `#59` is the browser flow for rubric and publish.

Report text states that a person decides employment outcomes.

## API contract

`GET /attempts/{id}/report`, `POST /attempts/{id}/report:publish`, `GET /attempts/{id}/report.csv`. Publish 409 `urn:skillforge:problem:manual-score-missing` when required.

## Data model

Existing `reports` table. Snapshot is immutable after publish in Phase 1.

## Security and tenant isolation

Candidate `reports.read` is own published report only. CSV uses the same authorization. Cross-tenant 404.

## Error handling

409 missing manual score or already published. 404 unpublished report for a candidate.

## Acceptance criteria

Those listed on issues #47–#50 and #59.

## Automated testing

Integration tests for publish gate, candidate scope, CSV columns, grouping, and counts. #59 is verified in a browser.

## Dependencies

#46 for #47. #47 for #48–#50. #44 and #47 for #59.

## Operational considerations

PDF and radar charts stay Phase 4.

## Out of scope

Hiring recommendations, AI narrative as official score.

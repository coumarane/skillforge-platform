# Spec: notifications and mail

- Spec id: `specs/010-notifications-and-mail`
- Issues: #29 (E5-02), #54 (E9-04), #206
- Phase: 1
- Requirements: FR-IAM-025, FR-NOT-001, FR-NOT-002, FR-PRIV-001, FR-PRIV-002
- Status of this document: approved 2026-12-19. Task status lives on the GitHub issues.
- ADRs: 0005, 0006

## Outcome

Candidate invitation mail and report-published mail go through the outbox. Local delivery lands in Mailpit. Templates include the organization name. Invitation mail also names the assessment, states that the submission will be scored, includes the retention period, and includes the privacy notice URL when one is stored.

## Functional requirements

- Raw invitation tokens are mailed and never stored.
- Redeem is single use and creates a candidate-scoped session.
- `#29` owns sending invitation mail.
- `#54` owns the invitation and report templates, including organization name.
- `#206` adds retention period, optional privacy notice URL, and the scoring statement to invitation mail. The staff purpose note stays off the mail.
- Local sink is Mailpit. No public SMTP in local compose.

## Technical design

Create invitation → store hash → outbox `notification.invitation` with assignment id, not the raw token in the outbox payload if the token can be regenerated. Because the raw token cannot be recovered from the hash, the create path puts the one-time token only in the in-memory send after commit, or stores an encrypted outbox payload that the worker decrypts with the installation secret and then discards. Chosen shape: encrypt the token in the outbox payload with the existing session secret material, decrypt in the worker, send, and never log the payload.

`#54` replaces inline strings with templates `invitation` and `report_published`.

## API contract

`POST /invitations` returns 201 without the raw token, except the documented local debug flag. Redeem stays `POST /invitations:redeem`.

## Data model

Existing `invitations` and `notifications` tables. Notification payload after send keeps template key and recipient, not the token.

## Security and tenant isolation

Hashed tokens, single use, rate limits from S4. Candidate session cannot list other candidates. Mailpit is local only.

## Error handling

Second redeem fails. Mail failure marks the notification `failed` and retries through the outbox.

## Acceptance criteria

- Raw token is not stored.
- Second redeem fails.
- Session cannot list other candidates.
- Mailpit receives the invitation in local compose.
- Templates include organization name.
- Invitation mail includes retention period and the privacy notice URL when stored, and omits the lawful basis note, scores, and any token beyond the existing single-use link.

## Automated testing

Integration tests with Mailpit or the notification port. Token absence in database and logs.

## Dependencies

#28 and #14 for #29. #29 and #47 for #54.

## Operational considerations

Production SMTP is operator configuration. This spec does not provision a mail vendor.

## Out of scope

Staff invitation mail can reuse the same port after #14; it is not required to close #29.

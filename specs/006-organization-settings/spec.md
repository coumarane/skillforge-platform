# Spec: organization settings, retention, region, quotas, branding

- Spec id: `specs/006-organization-settings`
- Issues: #16 (E3-03), #18 (E3-05), #206; used by #53
- Phase: 1
- Backlog ids: E3-03, E3-05
- Requirements: FR-ORG-004, FR-ORG-005, FR-ORG-006, FR-PRIV-001; PD-05, PD-08
- Status of this document: approved 2026-12-19. Retention default 180 days is the existing proposed default PD-05, not a new legal opinion. Task status lives on the GitHub issues.
- ADRs: 0004

## Outcome

An Organization Administrator reads and writes retention days, recorded data region, invitation lifetime override, quota document, branding fields, a privacy notice URL, and a staff-only purpose note. Legal hold is stored on the candidate and blocks deletion.

## Functional requirements

- `retention_days` has no default (Owner decision 2026-12-20, issue #232). It is counted after the assessment event closes and applies only when the organization activates `retention_auto_delete`.
- `region` is a recorded label. Cross-region routing is out of scope.
- Quotas store members, active attempts, and a Phase 2 workspace slot. Phase 1 stores them and does not enforce compute quotas.
- Branding stores logo asset id, accent color, and candidate-facing name. Phase 1 candidate UI may ignore branding.
- `privacyNoticeUrl` and `lawfulBasisNote` live in `organizations.settings`. Empty values are allowed. The note is staff-only and is not legal advice. The product does not choose a lawful basis and does not invent a legal retention period.

## Technical design

`PATCH /organizations/{id}` accepts a typed settings body. `org.settings.manage` covers region, invitation lifetime, quotas, branding, `privacyNoticeUrl` and `lawfulBasisNote`. `org.retention.manage` covers `retentionDays` and `retentionAutoDelete`. Activation needs a period in the same request. Both permissions belong to Organization Administrator.

Legal hold is `candidates.legal_hold`, changed by `candidates.write` or `candidates.delete`. The retention job (#53) skips held candidates.

## API contract

| Method | Path | Permission |
| --- | --- | --- |
| GET | `/organizations/{id}` | member or platform manage |
| PATCH | `/organizations/{id}` | `org.settings.manage` and, when `retentionDays` or `retentionAutoDelete` is present, `org.retention.manage` |
| POST | `/candidates/{id}:hold` | `candidates.delete` |
| POST | `/candidates/{id}:release-hold` | `candidates.delete` |

`retentionDays` range 1–3650. `invitationTtlHours` null or 1–720. Branding accent is `#RRGGBB` or empty.

## Data model

Existing `organizations` columns are enough. `#16` adds no table. Candidate hold uses the existing `legal_hold` column.

## Security and tenant isolation

Settings are organization-scoped. Cross-tenant ids return 404. Branding JSON is size-bounded and cannot store HTML.

## Error handling

422 for bounds. 409 on stale `version`. 404 across tenants.

## Acceptance criteria

- A new organization has `retentionDays = null` and `retentionAutoDelete = false`.
- GET and PATCH round-trip retention, region, quotas, branding, the privacy notice URL and the purpose note.
- Invitation mail includes organization name, assessment title, the retention period only when automatic deletion is active, and the privacy notice URL when stored, and omits the purpose note.
- A legal hold can be set and released; the candidate row remains organization-scoped.
- `#16` does not run deletion. The job is #53.

## Automated testing

Integration tests for default, round-trip, bounds, version conflict, hold, and cross-tenant 404.

## Dependencies

#10 done. #18 depends on #16. #53 depends on #16.

## Operational considerations

Changing retention does not rewrite existing `retention_delete_at`. Closing an event writes that timestamp.

## Out of scope

Deletion job (#53), branding UI, quota enforcement for workspaces.

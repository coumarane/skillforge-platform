# Privacy and compliance

| | |
| --- | --- |
| Status | Phase 0 design constraints. This is not a legal opinion and not a completed DPIA. |
| Version | 0.1.0 |
| Date | 2026-12-17 |

SkillForge is designed for self-hosted use by organizations that assess candidates and employees in Europe. The operator of a self-hosted install is typically the controller. A future hosted offering would make the SkillForge operator a processor or a controller depending on the contract. The software has to support both shapes: export, deletion, retention, purpose limitation, and an audit trail.

## 1. Roles

| Party | Role in a self-hosted install | Role if later hosted |
| --- | --- | --- |
| Organization using SkillForge | Controller for candidate and employee data | Controller |
| SkillForge legal entity, if one exists later | Not in the data path | Processor under a contract, unless it decides purposes itself |
| Identity provider (Keycloak or Entra ID) | Processor or separate controller for staff login | Same |
| Model provider for advisory AI | Not used unless enabled | Processor, only after a recorded decision |

Phase 0 does not sign a DPA. The product must be capable of meeting one.

## 2. Data inventory

| Data | Subject | Purpose | Proposed storage | Retention |
| --- | --- | --- | --- | --- |
| Staff name, email, OIDC subject | Employee or contractor | Authenticate and authorize | `users`, IdP | Life of the membership, then delete or anonymize |
| Candidate name and email | Candidate | Invite, report, access requests | `candidates` | Organization retention, if activated; otherwise until staff delete it |
| Submissions and drafts | Candidate | Assess the attempt | `submissions`, objects | Same as the candidate retention |
| Scores, rubrics, comments | Candidate | Explain the result | evaluations, reviews, reports | Same, unless the controller has a longer legal duty. The product supports legal hold. |
| Session metadata, IP hash | User | Security | `sessions` | Session lifetime plus 7 days |
| Audit metadata | Mixed | Accountability | `audit_events` | Proposed 12 months, no email in deletion events |
| Workspace logs | Candidate | Debug a practical exam | execution plane | Lifetime of the workspace plus 7 days, then delete. Not a covert recording. |
| Session recording | Candidate | Interview review, only if enabled | object storage | Same as the attempt, disclosed in advance |
| AI prompts and suggestions | Candidate | Advisory scoring | evaluation evidence | Same as the attempt, only if the feature is on |

Data minimization rules:

- No date of birth, national identifier, photo, or address in the core model.
- No biometric templates, no keystroke biometrics, no emotion inference, no gaze tracking.
- IP addresses are stored as a hash for session abuse detection, not as a location product.
- The skill profile is derived from scores the organization already has. It is not an inferred personality model.

## 3. Lawful processing

The software does not choose the lawful basis. It gives the controller a place to record it.

Invitation mail includes:

- The organization name.
- That the person is invited to a technical assessment and that the submission will be scored.
- A link to the organization's privacy notice when a URL is stored.
- The retention period in days, only when the organization has activated automatic deletion. Otherwise the mail states no period. This document does not invent a legal retention period.

The invitation screen is not required to repeat that copy in Phase 1.

`organizations.settings.privacyNoticeUrl` and `organizations.settings.lawfulBasisNote` are the fields. Empty values are allowed. The note is shown to staff, not mailed, and not treated as legal advice.

For employees assessed internally, the controller may rely on a different basis than for external applicants. The product does not need two code paths. It needs the notice URL to be accurate, which is the controller's text.

Consent, where the controller decides consent is the basis, must be as easy to withdraw as to give. Withdrawal uses the same deletion request. The product does not use pre-ticked consent.

## 4. Rights

| Right | Product behavior |
| --- | --- |
| Access and portability | `POST /candidates/{id}:export` produces JSON of profile, attempts, submissions, and published reports. The examination shell offers that export to the candidate for their own id. CSV of scores is a second file. No other candidate is included. |
| Rectification | Staff with `candidates.write` can correct name and email. Attempt snapshots are not silently rewritten; corrections to identity do not change historical submission bytes. |
| Erasure | Deletion job anonymizes or removes personal data, honors legal hold, writes a non-identifying audit event. |
| Restriction | Legal hold plus candidate status `archived` stops processing other than storage. Proposed: archived candidates cannot be invited to new events. |
| Objection | Handled operationally by the controller. The product's deletion and withdrawal status are the tools. |
| Human review | Reports state that a person decides. AI cannot set an official score. |

Export and deletion are available to the candidate for their own row and to organization staff with the permissions. A candidate does not need a staff account.

Target time: deletion completes within 30 days of the request, and the job itself runs at least daily so ordinary cases finish sooner. This is an operational target for the controller, implemented by the job, not a claim that a regulator has accepted it.

## 5. Retention and residency

Owner decision 2026-12-20: no organization deletes automatically by default, and no default period is approved. An organization administrator activates automatic deletion and gives `retention_days` in the same request; the change is audited. Until then deletion is an explicit staff request. The period is counted after the assessment event closes. Closing the event writes `retention_delete_at` on the related candidates if they have no other open assignment. A candidate with a newer assignment keeps the later date. When an event was never closed, the sweep treats a null `retention_delete_at` as due after the last event `window_end` plus `retention_days`. A candidate never assigned to an event has no retention start and is not swept; deleting such a profile is a staff action. Deletion erases the name and email everywhere SkillForge stores them, including mail records, and clears answers, drafts, reviewer comments, follow-up notes and published report comments. Scores remain, attached to an anonymous candidate.

Legal hold blocks the job and is audited when set and cleared.

Region: `organizations.region` records the intended region. Phase 1 deployments are single-region. The field does not route data. A multi-region SaaS design must not copy candidate databases across regions by default. That future design needs its own ADR. Until then, operators deploy the stack in the region they need and document it.

Backups follow the same retention ceiling. A backup that outlives the deletion window is a defect in the backup policy. The disaster-recovery design says backup retention must be less than or equal to the longest customer retention the operator promises, or backups must support selective restore that does not resurrect deleted candidates. Selective restore is hard; shorter backup retention is the Phase 1 recommendation for local and the production requirement before go-live.

## 6. Transparency of observation

Phase 4 only, and only when the organization enables it.

- The candidate sees a persistent banner naming the observer.
- The attempt snapshot records that observation was possible for this event, shown before start.
- Recording is a separate flag from live view. Both default off.
- There is no hidden second channel. The same flag gates the API.
- Recordings are deleted with the attempt.

If the banner cannot be rendered, the observe API stays closed.

## 7. Automated decision-making and the EU AI Act

Employment assessment can fall under high-risk AI uses when a system profiles people or contributes to decisions about a job. SkillForge's Phase 1 through Phase 3 scoring of objective tests is a deterministic rubric the organization configured. That is still sensitive personal data, and it is not an opaque model.

The advisory AI feature is optional, off by default, and incapable of setting the official score. The UI and the report must not present model output as the organization's conclusion.

The product shall not:

- Rank a population and recommend whom to hire.
- Infer protected characteristics.
- Use biometric identification or emotion recognition.
- Hide the criteria behind a model.

A controller who uses even advisory AI in hiring should complete their own assessment under the EU AI Act and GDPR. The software's contribution is the switch, the audit row, the human gate, and the absence of a hiring-rank feature. This document does not state that those measures are sufficient for a given customer.

Bias: objective items can still be biased in content. The product does not claim fairness from automation. Challenge analytics in Phase 4 show score distributions so authors can see items that behave oddly. They do not auto-adjust scores.

## 8. Processors and subprocessors

When AI is off and the install is self-hosted, subprocessors are chosen by the operator: hosting, backup, email, identity. The software does not phone home. There is no telemetry to a SkillForge vendor in this design. If telemetry is ever added, it defaults off and contains no candidate content. That would be a new ADR.

Email content includes the candidate's address, the organization name, the assessment title, the retention period, the invite link, and the privacy notice URL when one is stored. It does not include the staff purpose note or scores. Mail providers are therefore in the data path. Local development uses Mailpit and sends nothing externally.

## 9. Security measures relevant to GDPR Article 32

The security architecture is the measure list: access control, encryption in transit, encryption at rest by the operator, isolation of tenants, audit, backup, and minimization of credentials in the execution plane. Pseudonymization is used for session IP hashes and for deletion. It is not used to justify keeping submissions forever.

A personal-data breach procedure is an operator duty. The product helps by keeping audit events and by not spreading data into logs. The procedure itself should be written by the operator before production and is referenced from the deployment strategy as a go-live item.

## 10. Children

The product is for professional and employment assessment. It is not directed at children. Invitation flows do not add an age gate in Phase 1. Operators must not use it to assess children. If a deployment needs an age restriction, it belongs in the organization's process and the privacy notice.

## 11. Open items for the owner or counsel

| Item | Why it is open |
| --- | --- |
| Retention period | No default is approved. Each organization that activates automatic deletion chooses its period. |
| Whether staff IP hashes are required | Security versus minimization |
| Audit retention of 12 months | May need to match the operator's log policy |
| DPIA | Controller document, not a code deliverable |
| Hosted SaaS role as processor | No hosted service exists |
| AI vendor, region, and training-use prohibition | No vendor selected, feature off |

These items do not block Phase 1 knowledge assessments if the proposed defaults stay conservative: short retention, no AI, no recording, no telemetry.

# Software requirements specification

| | |
| --- | --- |
| Status | Phase 0 baseline. This is the requirements source of truth. |
| Version | 0.1.0 |
| Date | 2026-12-17 |
| Product | SkillForge |

Priority uses MoSCoW against the roadmap, not against a wish list. **Must** items in Phase 1 block that phase. Later-phase Must items are still required for the product, and they are not Phase 1 scope.

Wording: **shall** is a requirement. **Proposed** marks a Phase 0 default that the owner can override. Proposed defaults are listed in section 2 so they are not scattered as hidden decisions.

## 1. Introduction

### 1.1 Purpose

This specification defines what SkillForge must do so architecture, API, data, tests, and the backlog can be checked against one list.

### 1.2 Product boundary

SkillForge is a standalone assessment platform. It shall not depend on CTFd. External systems in scope are an OIDC provider, an S3-compatible object store, a PostgreSQL database, a Redis-protocol broker, and, in later phases, sandbox infrastructure the operator controls.

### 1.3 Actors

Platform Administrator, Organization Administrator, Challenge Author, Recruiter, Interviewer, Candidate, Auditor. Definitions and permission intent are in section 4.

### 1.4 Definitions

| Term | Meaning |
| --- | --- |
| Organization | The tenant. Owns candidates, challenges, assessments, and reports. |
| Challenge | A reusable assessment task family. |
| Challenge version | An immutable published revision of a challenge. |
| Assessment | A reusable template: selected challenge versions, weights, duration, and threshold. |
| Assessment event | A scheduled sitting, asynchronous or live, created from a template. |
| Assignment | The link between one candidate and one event. |
| Attempt | One candidate's execution of an assignment. Holds a snapshot taken at start. |
| Submission | The candidate's answer for one attempt item. |
| Evaluation | One scoring run of a submission or item against a criterion. |
| Workspace | An isolated execution environment bound to an attempt. Phase 2+. |
| Official score | A score a reviewer can publish. Advisory AI output is not an official score. |

## 2. Proposed defaults

These are not owner-confirmed product choices. They are the defaults the design uses until overridden.

| ID | Proposed default |
| --- | --- |
| PD-01 | External candidates authenticate with a single-use invitation token and receive a scoped session. Staff use OIDC. |
| PD-02 | Phase 1 identity provider is Keycloak. Entra ID is configured through the same OIDC adapter in the enterprise phase. |
| PD-03 | Phase 1 challenge libraries are private to the owning organization. |
| PD-04 | A report cannot be published while a mandatory manual criterion on that attempt is unscored. |
| PD-05 | Owner decision 2026-12-20: no default retention period and no automatic deletion by default. An organization administrator activates automatic deletion with an explicit period, counted after the assessment event closes. Legal hold suspends deletion. |
| PD-06 | The pass threshold is a percentage of the weighted maximum. If unset, the report has scores and no pass or fail flag. |
| PD-07 | "Threshold met" is informational. The product shall not present it as a hiring decision. |
| PD-08 | The deployment records one data region. Organization records store that region. Cross-region routing is future work. |
| PD-09 | Practical code execution remains disabled until the security acceptance list is approved. |
| PD-10 | The software license stays unset until the owner chooses one. |

## 3. Stakeholders and context

The primary buying and operating context is a European engineering organization running technical interviews and internal skill assessments. GDPR and the employment-related parts of the EU AI Act are design constraints. This document is not a legal opinion.

## 4. Access control

### 4.1 Roles

| ID | Requirement | Phase |
| --- | --- | --- |
| FR-IAM-001 | The system shall support the seven roles named in section 1.3. | 1 |
| FR-IAM-002 | A user shall be able to belong to multiple organizations with different roles in each. | 1 |
| FR-IAM-003 | Permissions shall be explicit strings checked on the server for every mutating and reading operation. | 1 |
| FR-IAM-004 | Organization data shall be isolated. A principal in organization A shall not read or write organization B's resources. | 1 |
| FR-IAM-005 | PostgreSQL row-level security shall enforce organization isolation as defense in depth, in addition to application checks. | 1 |
| FR-IAM-006 | The Candidate role shall grant access only to that candidate's assignments, attempts, and own profile. | 1 |
| FR-IAM-007 | The Auditor role shall grant access to audit events and configuration metadata in the organization. It shall not grant access to submissions, solutions, or hidden tests. | 1 |
| FR-IAM-008 | Challenge solutions and hidden tests shall be readable only by principals with an explicit solution permission, limited as defined in the permission catalog. | 1 |
| FR-IAM-009 | A Platform Administrator shall manage tenants without implicit access to candidate content. Content access shall be a separate, audited break-glass action with a recorded reason. | 1 |
| FR-IAM-010 | The system shall support granular permissions rather than role checks hardcoded in handlers. Roles map to permissions. | 1 |
| FR-IAM-011 | Custom organization-defined roles are a later extension. Phase 1 ships the seven system roles and the permission catalog. | 4 |

### 4.2 Authentication and sessions

| ID | Requirement | Phase |
| --- | --- | --- |
| FR-IAM-020 | Staff authentication shall use OpenID Connect authorization code flow with PKCE. | 1 |
| FR-IAM-021 | The browser shall keep a server-side session in an HTTP-only cookie. Access tokens shall not be stored in browser local storage. | 1 |
| FR-IAM-022 | Sessions shall be revocable. Logout and administrative suspension shall invalidate the server session. | 1 |
| FR-IAM-023 | Local and self-hosted installations shall be able to use Keycloak. | 1 |
| FR-IAM-024 | The OIDC adapter shall be capable of pointing at Microsoft Entra ID without an authentication rewrite. | 4 |
| FR-IAM-025 | Candidate invitations shall be single-use, expiring, and stored only as a hash of the token. | 1 |
| FR-IAM-026 | Redeeming an invitation shall not grant organization administration, authoring, or access to other candidates. | 1 |
| FR-IAM-027 | Authentication events shall be written to the audit log. | 1 |

### 4.3 Permission catalog

Handlers check these permissions. Possession of a role is not itself the check.

| Permission | Org Admin | Author | Recruiter | Interviewer | Candidate | Auditor | Platform Admin |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `platform.organizations.manage` | | | | | | | yes |
| `platform.audit.read` | | | | | | | yes |
| `org.settings.manage` | yes | | | | | | break-glass |
| `org.members.manage` | yes | | | | | | |
| `org.teams.manage` | yes | | | | | | |
| `org.branding.manage` | yes | | | | | | |
| `org.retention.manage` | yes | | | | | | |
| `org.audit.read` | yes | | | | | yes | break-glass |
| `challenges.read` | yes | yes | yes | yes | assigned only | | |
| `challenges.write` | yes | yes | | | | | |
| `challenges.publish` | yes | yes | | | | | |
| `challenges.solutions.read` | yes | yes | | assigned assessments | | | break-glass |
| `candidates.read` | yes | | yes | yes | self | | break-glass |
| `candidates.write` | yes | | yes | | | | |
| `candidates.export` | yes | | | | self, own data | | break-glass |
| `candidates.delete` | yes | | | | | | |
| `assessments.read` | yes | | yes | yes | assigned | | |
| `assessments.write` | yes | | yes | yes | | | |
| `assessments.schedule` | yes | | yes | yes | | | |
| `assessments.invite` | yes | | yes | | | | |
| `assessments.monitor` | yes | | yes | yes | | | |
| `assessments.score` | yes | | | yes | | | |
| `reports.read` | yes | | yes | yes | own published | | |
| `reports.publish` | yes | | yes | yes | | | |
| `attempts.take` | | | | | yes | | |
| `workspaces.observe` | | | | yes, Phase 4 | | | |

Reading the table: "yes" grants the permission. "break-glass" grants nothing until the audited break-glass action exists (E2-06). A scoped cell such as "self" or "assigned" means the permission, if granted, is narrowed by the service to the principal's own data. Phase 1 does not grant the Candidate `challenges.read`, `assessments.read` or `candidates.read`: a candidate reads the assigned item and assessment through the attempt view under `attempts.take`, and granting the staff permission would open staff routes. `apps/api/src/skillforge/permissions.py` records each scoped decision and a unit test holds the code to this table.

An Interviewer's solution access is limited to challenge versions included in events they can monitor. A Recruiter does not receive solution access. That split is deliberate: recruiting coordination should not require the answer key.

## 5. Organization management

| ID | Requirement | Phase |
| --- | --- | --- |
| FR-ORG-001 | An authorized principal shall create an organization with a unique slug, display name, and active status. | 1 |
| FR-ORG-002 | An Organization Administrator shall invite, suspend, and remove members. | 1 |
| FR-ORG-003 | The system shall support teams within an organization and membership of users in teams. | 1 |
| FR-ORG-004 | Organization settings shall include retention period, invitation lifetime override, and a recorded data region. | 1 |
| FR-ORG-005 | Resource quotas shall be representable per organization: members, active attempts, and, from Phase 2, concurrent workspaces. | 1 schema, 2 enforcement for compute |
| FR-ORG-006 | Branding (logo, accent color, candidate-facing name) shall be configurable without forking the application. | 4 UI; 1 schema |
| FR-ORG-007 | Suspending an organization shall block new sessions and new attempts and shall leave audit history intact. | 1 |
| FR-ORG-008 | Organization deletion shall follow the retention and export rules in section 14. It shall not be a silent cascade that skips the audit record. | 1 |

## 6. Challenge management

| ID | Requirement | Phase |
| --- | --- | --- |
| FR-CHAL-001 | Authors shall create challenges owned by one organization. | 1 |
| FR-CHAL-002 | A challenge shall have categories, skills, tags, difficulty, estimated duration, and a maximum score. | 1 |
| FR-CHAL-003 | Difficulty shall be one of: beginner, intermediate, advanced, expert. | 1 |
| FR-CHAL-004 | Instructions shall be Markdown rendered as sanitized HTML. | 1 |
| FR-CHAL-005 | A challenge version shall move through draft, in review, published, and archived. | 1 |
| FR-CHAL-006 | Publishing a version shall freeze its instructions, type configuration, criteria, and asset digests. Later edits require a new version. | 1 |
| FR-CHAL-007 | Attempts shall reference the challenge version captured at start, not "whatever is published now". | 1 |
| FR-CHAL-008 | Authors shall duplicate a challenge into a new draft. | 1 |
| FR-CHAL-009 | Authors shall preview a draft as a candidate would see it, without persisting an official attempt. | 1 |
| FR-CHAL-010 | Starter files and downloadable resources shall be attachable as public assets. | 1 for files; 2 for workspace mount |
| FR-CHAL-011 | Solutions and hidden tests shall be stored as confidential assets, separate from public assets. | 1 |
| FR-CHAL-012 | Weighted evaluation criteria shall belong to the challenge version and travel into the attempt snapshot. | 1 |
| FR-CHAL-013 | Prerequisites between challenge versions shall be recordable. Enforcement during assembly is a warning in Phase 1 and a hard gate only when the template says so. | 1 |
| FR-CHAL-014 | Import and export of a challenge package shall be supported. | 3 |
| FR-CHAL-015 | Authors shall be able to start from a template. | 3 |
| FR-CHAL-016 | The engine shall support randomized variants that select from an author-defined set at attempt start and then freeze the selection in the snapshot. | 3 |
| FR-CHAL-017 | Each challenge type shall declare its configuration schema, submission shape, execution needs, and evaluation strategies. | 1 for the registry; types land in their phase |
| FR-CHAL-018 | The core attempt loop shall not branch on challenge type with a growing conditional. Type behavior lives in the type registry. | 1 |

### 6.1 Challenge types

The registry shall be able to accept the types below. Implementation phases are binding.

| Type key | Phase |
| --- | --- |
| `single_choice`, `multiple_choice`, `true_false` | 1 |
| `free_text`, `scenario` | 1, manual scoring |
| `code_completion`, `programming`, `code_review` | 2 |
| `linux_troubleshooting`, `docker_troubleshooting` | 2 |
| `sql` | 2 for a constrained SQL runner; earlier only as free text |
| `kubernetes_troubleshooting`, `terraform`, `cicd`, `gitops` | 3 |
| `cloud_infrastructure`, `security_compliance` | 3 |
| `system_design`, `architecture_diagram`, `incident_response`, `finops` | 3 for structured submission; 1 may use `scenario` as a manual precursor |

### 6.2 Challenge as Code

| ID | Requirement | Phase |
| --- | --- | --- |
| FR-CHAL-030 | A challenge package shall be describable as versioned YAML validated by a published schema. | 3 |
| FR-CHAL-031 | A package shall be able to contain `challenge.yaml`, `README.md`, `starter/`, `setup/`, `tests/`, `policies/`, and `solutions/`. | 3 |
| FR-CHAL-032 | Export to a candidate or to an untrusted workspace shall omit `tests/`, `policies/`, and `solutions/` unless the caller has solution permission and the destination is not a candidate workspace. | 3 |
| FR-CHAL-033 | A future CLI shall validate, package, and publish challenges. The CLI is not part of Phase 1. The schema and the in-product model shall match, so the CLI is not a second challenge language. | 3 |

## 7. Assessment management

| ID | Requirement | Phase |
| --- | --- | --- |
| FR-ASMT-001 | Recruiters and interviewers shall create assessment templates from published challenge versions. | 1 |
| FR-ASMT-002 | A template shall set per-item weight, mandatory flag, duration, and an optional passing threshold. | 1 |
| FR-ASMT-003 | A template shall record whether challenge order is randomized. Randomization happens at attempt start and is stored in the snapshot. | 1 |
| FR-ASMT-004 | A template shall record permitted tools and documentation policy. Phase 1 records the policy and shows it to the candidate. Technical enforcement of network and tool restrictions arrives with workspaces in Phase 2. | 1 policy, 2 enforcement |
| FR-ASMT-005 | An event shall be either `asynchronous` or `live`. | 1 |
| FR-ASMT-006 | An event shall have a schedule window. Assignments cannot start outside that window. | 1 |
| FR-ASMT-007 | Authorized users shall invite one candidate or a batch. Batch invite is a series of individual assignments, not a shared login. | 1 |
| FR-ASMT-008 | Authorized users shall cancel or reschedule an event. In-progress attempts are cancelled explicitly; they are not silently rewritten. | 1 |
| FR-ASMT-009 | Authorized users shall monitor assignment status. | 1 |
| FR-ASMT-010 | Candidate-specific accommodations shall be able to extend duration. The extension is server-side and included in `server_deadline_at`. | 1 |
| FR-ASMT-011 | Reviewers shall open submissions after the candidate submits, or during a live event when the template allows interviewer visibility. | 1 for post-submit; 4 for live view |
| FR-ASMT-012 | Publishing a report is an explicit action, separate from the last automatic score update. | 1 |

## 8. Candidate management

| ID | Requirement | Phase |
| --- | --- | --- |
| FR-CAND-001 | A candidate profile shall be organization-scoped and shall not be readable by another organization. | 1 |
| FR-CAND-002 | The system shall store the minimum identity data required to invite and report: name, email, optional position, status. | 1 |
| FR-CAND-003 | The system shall support job positions owned by the organization. | 1 |
| FR-CAND-004 | A candidate shall have a status of invited, active, withdrawn, archived, deletion pending, or deleted. | 1 |
| FR-CAND-005 | The system shall retain assessment history for the configured retention period. | 1 |
| FR-CAND-006 | Interviewer notes shall be separate from the official score and visible to scoring roles, not to the candidate, unless the organization publishes them. | 1 |
| FR-CAND-007 | A skill profile shall be derived from published criterion scores. It is an explanation aid, not a rank across candidates. | 1 basic; 4 richer matrix |
| FR-CAND-008 | An authorized user, and the candidate for their own data, shall be able to export candidate data in a documented machine-readable format. | 1 |
| FR-CAND-009 | Deletion shall remove or irreversibly anonymize personal data according to the privacy design, and shall leave a non-identifying audit fact that a deletion occurred. | 1 |
| FR-CAND-010 | The product shall not collect biometric identifiers, emotion inference, or covert monitoring signals. | All phases |

## 9. Candidate workspace

| ID | Requirement | Phase |
| --- | --- | --- |
| FR-WORK-001 | The candidate shall see instructions, item navigation, progress, and a server-driven deadline. | 1 |
| FR-WORK-002 | The displayed remaining time shall be computed from `server_deadline_at` and a server timestamp. The client clock is not authoritative. | 1 |
| FR-WORK-003 | Answers shall autosave. A refresh, a closed laptop, or a short network loss shall not drop the last acknowledged save. | 1 |
| FR-WORK-004 | The client shall resynchronize attempt state after reconnect. Conflict handling uses the item draft version. | 1 |
| FR-WORK-005 | Final submission shall require an explicit confirmation. | 1 |
| FR-WORK-006 | Submission at or before the server deadline shall be accepted. Submission after the deadline shall be rejected and the attempt marked expired if it was not already submitted. | 1 |
| FR-WORK-007 | The workspace shall show loading, empty, error, and saved states. | 1 |
| FR-WORK-008 | Phase 2 shall add a Monaco editor, a file explorer, an xterm.js terminal, test execution, a test result panel, and environment status. | 2 |
| FR-WORK-009 | Phase 3 shall add an architecture diagram editor using the selected diagram component. | 3 |
| FR-WORK-010 | Documentation access inside a practical workspace shall follow the assessment policy. Default for practical tasks is restricted egress. | 2 |
| FR-WORK-011 | The candidate shall be told, before a live observed session starts, that observation or recording is enabled. | 4 |

## 10. Interviewer workspace

| ID | Requirement | Phase |
| --- | --- | --- |
| FR-INT-001 | Interviewers shall see assignment and item status for events they can monitor. | 1 |
| FR-INT-002 | Interviewers shall read submitted answers for those events. | 1 |
| FR-INT-003 | Interviewers shall apply a rubric, leave comments, and record a manual score per criterion. | 1 |
| FR-INT-004 | Interviewers shall add follow-up notes attached to the attempt. Follow-up notes are not hidden tests. | 1 |
| FR-INT-005 | A skill matrix for one candidate shall show criterion groups and scores. | 1 basic |
| FR-INT-006 | Side-by-side comparison shall present scores and evidence, not a single blended rank. | 4 |
| FR-INT-007 | Live workspace observation shall be limited to authorized interviewers, audited, and visible to the candidate. | 4 |
| FR-INT-008 | Session recording, if enabled by the organization, shall be announced, access-controlled, retained under the same policy as the attempt, and exportable on a valid request. | 4 |

## 11. Evaluation

| ID | Requirement | Phase |
| --- | --- | --- |
| FR-EVAL-001 | The engine shall score a criterion through a registered strategy, not through type-specific conditionals in the core. | 1 |
| FR-EVAL-002 | Phase 1 strategies shall include exact match, multiple-answer match, and manual rubric. | 1 |
| FR-EVAL-003 | Regular-expression strategies shall enforce a timeout, a maximum input size, and a maximum pattern size. | 2, when used for code output |
| FR-EVAL-004 | The engine shall support partial credit and weighted criteria. | 1 |
| FR-EVAL-005 | Each automated evaluation shall record strategy key, strategy version, score, maximum, timestamps, and evidence. | 1 |
| FR-EVAL-006 | Automated evaluations shall time out and record `timed_out` rather than retry forever. | 1 |
| FR-EVAL-007 | Retries shall be explicit and shall not destroy the previous evidence record. | 1 |
| FR-EVAL-008 | Hidden tests and trusted scripts shall execute outside the candidate workspace. | 2 |
| FR-EVAL-009 | The official score shall not be taken from a value asserted only by a process the candidate controlled. | 2 |
| FR-EVAL-010 | Later strategies shall be addable for unit tests, integration scripts, Kubernetes API checks, Terraform plan checks, OPA and Conftest, security scanners, and code-quality tools. | 2–3 |
| FR-EVAL-011 | An AI strategy may attach an advisory narrative and a suggested score. It shall not set the official criterion score. A human score is required for that criterion to count as scored. | 4 |
| FR-EVAL-012 | Evaluators shall be versioned. An attempt records the version that scored it. | 1 |

## 12. Reporting

| ID | Requirement | Phase |
| --- | --- | --- |
| FR-REP-001 | A report shall show the total score, the maximum, per-criterion scores, and links to evidence available to that reader. | 1 |
| FR-REP-002 | The report shall group scores by skill where criteria declare skills. | 1 |
| FR-REP-003 | The report shall include interviewer comments that the publisher chose to include. | 1 |
| FR-REP-004 | Strengths and weaknesses shall be listings of high- and low-scoring skills, computed from published scores, and labeled as descriptive. | 1 |
| FR-REP-005 | Organization statistics shall cover completion counts, duration, and score distribution for a template. They shall not rank humans into a hiring shortlist automatically. Phase 1 exposes `GET /assessments/{id}/completion`. | 1 basic; 4 richer |
| FR-REP-006 | CSV export of scores shall be available to `reports.read`. | 1 |
| FR-REP-007 | PDF export shall be available. | 4 |
| FR-REP-008 | Radar charts shall visualize skill groups for a single candidate. | 4, with the chart component; a table satisfies Phase 1 |
| FR-REP-009 | Challenge analytics shall report attempt counts and score distribution by challenge version. They shall not silently rewrite a published version's difficulty. | 4 |

## 13. Audit, notifications, administration

| ID | Requirement | Phase |
| --- | --- | --- |
| FR-AUD-001 | The system shall append an audit event for authentication, authorization denials that indicate probing, membership changes, publication, invitation issuance, submission, scoring, report publication, export, deletion, and break-glass access. | 1 |
| FR-AUD-002 | Audit records shall be append-only to the application role. | 1 |
| FR-AUD-003 | Audit records shall include actor, organization, action, resource type, resource id, time, and correlation id. | 1 |
| FR-AUD-004 | The system shall be able to chain audit hashes so tampering is detectable. | 1 design in schema; verification job may be Phase 1 if small, otherwise the hash columns land in Phase 1 and the verifier in the same phase because the requirement is tamper-evidence |
| FR-NOT-001 | Invitation and report-published messages shall be sendable through a notification port. | 1 |
| FR-NOT-002 | Local development shall capture mail rather than deliver it to the public internet. | 1 |
| FR-ADM-001 | A Platform Administrator shall create, suspend, and inspect organizations. | 1 |
| FR-ADM-002 | Health and readiness endpoints shall exist and shall not require a user session. They shall not leak dependency secrets. | 1 |

## 14. Privacy

| ID | Requirement | Phase |
| --- | --- | --- |
| FR-PRIV-001 | The product shall support a recorded purpose for processing candidate data at invitation time. | 1 |
| FR-PRIV-002 | Invitation copy shall identify the organization and the assessment and shall not hide the fact of scoring. | 1 |
| FR-PRIV-003 | The candidate shall be able to request export of their data held by the organization. | 1 |
| FR-PRIV-004 | Authorized deletion shall complete within the operational window defined in the privacy design, default 30 days after the request, sooner if no legal hold applies and the operator runs the job. | 1 |
| FR-PRIV-005 | Retention configuration shall drive a deletion job. The job shall be idempotent. | 1 |
| FR-PRIV-006 | Live observation and recording shall be disclosed before they start. | 4 |
| FR-PRIV-007 | The product shall not make a hiring decision. Reports shall say that a person is responsible for any employment decision. | All phases |
| FR-PRIV-008 | Logs, traces, and error messages shall not contain candidate source code, invitation tokens, session secrets, or hidden tests. | All phases |

## 15. Sandbox and execution

These requirements bind Phase 2 and later. Phase 1 must not expose an execution API that runs candidate code.

| ID | Requirement | Phase |
| --- | --- | --- |
| FR-SBX-001 | Sandbox providers shall implement provision, start, stop, status, execute, collect artifacts, and destroy. | 2 |
| FR-SBX-002 | Lifecycle operations shall be asynchronous, idempotent, and recoverable after a worker restart. | 2 |
| FR-SBX-003 | Workspace state shall be one of: requested, provisioning, ready, running, stopping, completed, failed, expired, destroying, destroyed. | 2 |
| FR-SBX-004 | Workspaces shall expire automatically and shall be destroyed by a reconciliation loop. | 2 |
| FR-SBX-005 | The first provider shall run untrusted work with a strong isolation boundary (gVisor, Kata, or a disposable VM), non-root, dropped capabilities, seccomp, and a default-deny network policy. | 2 |
| FR-SBX-006 | Candidate environments shall not receive platform credentials, the host Docker socket, or privileged mode. | 2 |
| FR-SBX-007 | Metadata endpoints and unrestricted egress shall be blocked by default. | 2 |
| FR-SBX-008 | CPU, memory, process, storage, and execution time limits shall be enforced. | 2 |
| FR-SBX-009 | Additional providers (dedicated Kubernetes, Coder, VMs, AWS, Azure) shall plug into the same interface. None of them is required for the first practical release except the one chosen in the sandbox ADR. | 3–4 |

## 16. Non-functional requirements

| ID | Requirement | Notes |
| --- | --- | --- |
| NFR-SEC-001 | Transport carrying sessions or candidate data shall be TLS in every deployed environment except the documented local compose network. | |
| NFR-SEC-002 | Sensitive columns and object storage shall be encrypted at rest in deployed environments. | Operator responsibility, documented |
| NFR-SEC-003 | Rate limits shall apply to login, invitation redemption, submission, and execution requests. | Phase 1 for auth and submission |
| NFR-SEC-004 | Uploaded files shall be size-limited, type-checked, and stored outside the application filesystem. | |
| NFR-SEC-005 | Dependencies shall be locked, scanned, and built reproducibly. | Phase 1 CI |
| NFR-PRIV-001 | Personal data shall be limited to fields required by a named feature. | |
| NFR-REL-001 | A worker restart shall not lose an accepted submission. Acceptance is a database commit. | |
| NFR-REL-002 | Outbox publication shall retry until the handler succeeds or a dead-letter state is recorded. | |
| NFR-PERF-001 | Design target: p95 under 300 ms for ordinary CRUD reads on a warm control plane, excluding evaluation and provisioning. | Target, not a measured result |
| NFR-PERF-002 | Design target: objective evaluation of a knowledge item completes in under 5 seconds excluding queue wait. | Target |
| NFR-A11Y-001 | Interactive UI shall be keyboard-operable and shall meet WCAG 2.2 AA as the design target. | Verified with the UI, not by this document |
| NFR-A11Y-002 | The UI shall support light and dark themes and shall not encode status by color alone. | |
| NFR-I18N-001 | User-facing strings shall be extractable. Phase 1 ships English only. | |
| NFR-OBS-001 | Logs shall be JSON with correlation id, organization id where known, and actor id where known. | |
| NFR-OBS-002 | Traces shall cross the API and the worker for an evaluation. | |
| NFR-OPS-001 | Schema changes in deployed environments shall be Alembic revisions. | |
| NFR-OPS-002 | The control plane shall expose readiness that fails when the database is unreachable. | |
| NFR-OPS-003 | Backups and restore shall meet the targets in the disaster-recovery design. | Targets, proven when an environment exists |
| NFR-COMPAT-001 | Dependency versions shall be pinned. Images shall not use a floating `latest` tag. | |

## 17. External interfaces

| Interface | Requirement |
| --- | --- |
| HTTP API | `/api/v1`, documented in `docs/api/API_DESIGN.md` |
| Realtime | Specified for terminal, status, progress, and observation. Phase 1 timer sync may poll. WebSockets are required before the terminal ships. |
| OIDC | Authorization code + PKCE |
| Object storage | S3 API |
| Mail | SMTP or a capture sink behind one port |
| Identity administration | Not required. Users arrive via OIDC login or invitation. |

## 18. Constraints

- Modular monolith for the control plane.
- Python and TypeScript stacks as decided in ADR 0003, unless a later ADR changes them.
- No Kafka in the first four phases unless an ADR shows the outbox and broker cannot meet a stated requirement.
- No paid cloud spend without approval.
- Self-hosted first. SaaS is a deployment mode the model allows, not a Phase 1 deliverable.

## 19. Acceptance of this specification

This specification is accepted as the Phase 0 requirements baseline when the owner accepts Phase 0. Individual proposed defaults in section 2 remain open until the owner confirms or replaces them. Replacing a default updates this section, the affected FR if the behavior changes, and the backlog.

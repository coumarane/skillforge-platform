# User stories

| | |
| --- | --- |
| Status | Phase 0 baseline |
| Version | 0.1.0 |
| Date | 2026-12-17 |

Stories use the form "As a … I can … so that …". Acceptance criteria are testable. Backlog IDs are assigned in `PRODUCT_BACKLOG.md` and use the same `US-` numbers.

Priority: **P0** required for the phase named, **P1** required for the product but not the first slice of that phase, **P2** valuable and scheduled later.

## Identity and tenancy

### US-001 Sign in with the organization identity provider

**As an** Organization Administrator, **I can** sign in with the configured OIDC provider **so that** SkillForge does not keep a separate password database for staff.

- Priority: P0, Phase 1. Requirements: FR-IAM-020, FR-IAM-021, FR-IAM-023.
- Given a Keycloak realm and a valid user, when the user completes the authorization code flow, then SkillForge creates a server session and sets an HTTP-only cookie.
- Access and refresh tokens are not written to `localStorage` or `sessionStorage`.
- An invalid or expired OIDC callback shows an error and creates no session.
- The sign-in is audit-logged without storing the authorization code.

### US-002 Work in more than one organization

**As a** user who consults for two companies, **I can** belong to both organizations with different roles **so that** my permissions match the engagement.

- Priority: P0, Phase 1. Requirements: FR-IAM-002, FR-IAM-004.
- After login the user sees only organizations where membership is active.
- Choosing an organization scopes every subsequent request to that organization.
- A resource id from the other organization returns 404 for that session.
- The same person can be an Interviewer in one organization and a Candidate in another.

### US-003 Administer a tenant without reading candidate answers

**As a** Platform Administrator, **I can** create and suspend organizations **so that** I can operate the installation without browsing assessment content.

- Priority: P0, Phase 1. Requirements: FR-IAM-009, FR-ADM-001.
- Platform permissions allow organization lifecycle operations.
- Opening a candidate submission without a break-glass reason is denied and audited.
- Break-glass access requires a reason, is time-bounded in the design, and writes an audit event before data is returned.

### US-004 Review what happened

**As an** Auditor, **I can** read the organization's audit trail **so that** I can reconstruct administrative actions without seeing answer keys.

- Priority: P0, Phase 1. Requirements: FR-IAM-007, FR-AUD-001.
- The auditor can list audit events for their organization.
- The auditor cannot open solutions, hidden tests, or submission bodies.
- Audit rows cannot be updated or deleted through the application API.

## Organization administration

### US-010 Invite a colleague and give them a role

**As an** Organization Administrator, **I can** add a member and assign system roles **so that** authors, recruiters, and interviewers have the right access.

- Priority: P0, Phase 1. Requirements: FR-ORG-002, FR-IAM-010.
- The admin can assign any system role except Platform Administrator.
- A Recruiter cannot be given solution access by this flow.
- Suspending a member revokes their active sessions for that organization.
- The change is audit-logged.

### US-011 Group interviewers into a team

**As an** Organization Administrator, **I can** create a team and add members **so that** scheduling can refer to a group rather than a loose list of people.

- Priority: P1, Phase 1. Requirements: FR-ORG-003.
- Teams are organization-scoped.
- A member of another organization cannot be added.

### US-012 Set how long candidate data is kept

**As an** Organization Administrator, **I can** set a retention period **so that** candidate profiles and attempts are deleted when the period ends.

- Priority: P0, Phase 1. Requirements: FR-ORG-004, FR-PRIV-005, PD-05.
- There is no default period. Automatic deletion starts only when the administrator activates it with a period, counted after the event closes.
- A legal hold on a candidate stops deletion until the hold is released.
- The retention job is safe to run twice.

## Challenge authoring

### US-020 Draft a multiple-choice question

**As a** Challenge Author, **I can** write a single-choice question with Markdown instructions and weighted criteria **so that** recruiters can reuse it.

- Priority: P0, Phase 1. Requirements: FR-CHAL-001, FR-CHAL-004, FR-CHAL-012, FR-CHAL-017.
- The draft stores options, the correct option, difficulty, duration, skills, and tags.
- The correct option is a confidential part of the version and is not returned by the candidate-facing API.
- Instructions reject raw HTML that the sanitizer would drop, or the sanitizer removes it before display. The candidate never receives unsanitized HTML.

### US-021 Publish an immutable version

**As a** Challenge Author, **I can** submit a draft for review and publish it **so that** in-flight assessments are not affected by later edits.

- Priority: P0, Phase 1. Requirements: FR-CHAL-005, FR-CHAL-006, FR-CHAL-007.
- A published version rejects changes to instructions, options, and criteria.
- Archiving a published version does not change those fields.
- An attempt started before publication of a newer version keeps the original version id in its snapshot.

### US-022 Preview as a candidate

**As a** Challenge Author, **I can** preview a draft **so that** I can check wording without creating a scored attempt.

- Priority: P1, Phase 1. Requirements: FR-CHAL-009.
- Preview renders instructions and public assets.
- Preview does not appear in candidate history or reports.

### US-023 Duplicate a challenge

**As a** Challenge Author, **I can** duplicate a published challenge **so that** I can adapt it without editing the published version.

- Priority: P1, Phase 1. Requirements: FR-CHAL-008.
- The duplicate is a new draft in the same organization.
- Confidential assets are copied for authors and are not marked public.

### US-024 Write a scenario that a person will score

**As a** Challenge Author, **I can** publish a scenario question with a rubric **so that** interviewers score reasoning consistently.

- Priority: P0, Phase 1. Requirements: FR-CHAL-012, FR-EVAL-002.
- The rubric has named criteria and weights.
- The candidate API does not include internal scoring notes marked confidential.

## Assessments and invitations

### US-030 Build a reusable assessment

**As a** Recruiter, **I can** assemble published challenges into a template with weights, a duration, and a threshold **so that** every candidate receives the same structure.

- Priority: P0, Phase 1. Requirements: FR-ASMT-001, FR-ASMT-002, FR-ASMT-003.
- Only published versions can be added.
- Weights are positive numbers. The template stores whether order is randomized.
- An unset threshold stores scores without a pass flag (PD-06, PD-07).

### US-031 Schedule a take-home window

**As a** Recruiter, **I can** open an asynchronous event with a start and end **so that** candidates can only begin during that window.

- Priority: P0, Phase 1. Requirements: FR-ASMT-005, FR-ASMT-006.
- A start attempt before the window is rejected.
- A start attempt after the window is rejected.

### US-032 Invite a candidate

**As a** Recruiter, **I can** invite a candidate by email with a single-use expiring link **so that** they can enter only their own assessment.

- Priority: P0, Phase 1. Requirements: FR-IAM-025, FR-IAM-026, FR-ASMT-007, FR-PRIV-002.
- The stored token is a hash.
- The message names the organization and the assessment.
- Using the link twice fails the second time.
- An expired link fails and does not create a session.
- The resulting session can call only candidate attempt APIs for that assignment.

### US-033 Invite several candidates

**As a** Recruiter, **I can** invite a list of candidates to the same event **so that** each person still has a private assignment.

- Priority: P1, Phase 1. Requirements: FR-ASMT-007.
- Each row creates its own assignment and invitation.
- A failure on one address does not roll back invitations already committed. The response reports per-row status.
- Candidates cannot see each other.

### US-034 Extend time for one candidate

**As a** Recruiter, **I can** record an accommodation that extends the duration **so that** the server deadline includes the extension.

- Priority: P0, Phase 1. Requirements: FR-ASMT-010, FR-WORK-002.
- The extension is applied when the attempt starts, or immediately if already started and the new deadline is later.
- The client countdown follows the updated server deadline.

### US-035 Cancel an event

**As a** Recruiter, **I can** cancel an event **so that** nobody can start it, and in-progress attempts are cancelled only when I confirm that.

- Priority: P1, Phase 1. Requirements: FR-ASMT-008.
- Cancel is audited.
- Submitted attempts remain readable.

## Candidate examination

### US-040 Resume after a refresh

**As a** Candidate, **I can** refresh the browser and continue **so that** a network blip does not destroy my answers or reset the official deadline.

- Priority: P0, Phase 1. Requirements: FR-WORK-002, FR-WORK-003, FR-WORK-004.
- The last acknowledged draft is present after reload.
- The remaining time matches the server deadline within one poll interval.
- A conflicting write returns a conflict the UI can explain. The server does not silently drop either version without a defined rule: last acknowledged version wins only when the client sends the current version.

### US-041 Submit before the deadline

**As a** Candidate, **I can** confirm final submission **so that** my answers are locked and queued for scoring.

- Priority: P0, Phase 1. Requirements: FR-WORK-005, FR-WORK-006.
- The confirmation step is explicit.
- A second submit is idempotent and does not create a second attempt.
- A submit after `server_deadline_at` is rejected.

### US-042 See what I am allowed to use

**As a** Candidate, **I can** read the documentation and tools policy for the assessment **so that** I know the rules before I start.

- Priority: P1, Phase 1. Requirements: FR-ASMT-004.
- The policy text is part of the attempt snapshot.
- Phase 1 does not claim to block external websites. That enforcement is Phase 2.

### US-050 Use an editor and a terminal

**As a** Candidate, **I can** edit files and run commands in a browser workspace **so that** I can complete a practical task without a local setup.

- Priority: P0, Phase 2. Requirements: FR-WORK-008, FR-SBX-001.
- The workspace reaches `running` before the terminal connects.
- The terminal reconnects without destroying the workspace.
- This story is blocked by the security acceptance list.

### US-051 Run the tests I am allowed to see

**As a** Candidate, **I can** run the public tests and see their results **so that** I can iterate before submitting.

- Priority: P0, Phase 2. Requirements: FR-EVAL-008, FR-WORK-008.
- Public test output is visible to the candidate.
- Hidden tests are not listed, not readable, and not executed inside the candidate workspace.

## Scoring and reporting

### US-060 Receive an automatic score on objective items

**As an** Interviewer, **I can** see exact-match and multiple-answer scores with the criterion that produced them **so that** I can explain the result.

- Priority: P0, Phase 1. Requirements: FR-EVAL-001, FR-EVAL-002, FR-EVAL-004, FR-EVAL-005.
- Each criterion has a score, a maximum, a strategy, and a strategy version.
- Partial credit for multiple-answer items follows the criterion configuration.
- The candidate's own client cannot submit a score field that the server trusts.

### US-061 Score a written answer with a rubric

**As an** Interviewer, **I can** score each rubric row and comment **so that** narrative work has an official score.

- Priority: P0, Phase 1. Requirements: FR-INT-003, FR-EVAL-002, PD-04.
- Saving a rubric writes the reviewer id and time.
- The report stays unpublished until every mandatory manual criterion is scored.
- A second reviewer can be recorded. Phase 1 uses the latest submitted manual score as official and keeps the previous row.

### US-062 Publish a report the candidate can open

**As a** Recruiter, **I can** publish a report **so that** the candidate sees their own results and nobody else's.

- Priority: P0, Phase 1. Requirements: FR-REP-001, FR-ASMT-012, FR-PRIV-007.
- The candidate sees the report only after publication, and only their own.
- The report states that a person is responsible for any employment decision.
- CSV export contains the same figures as the report and no hidden tests.

### US-063 Compare evidence later

**As an** Interviewer, **I can** compare two candidates on the same template by criterion **so that** the discussion stays on evidence rather than a single blended rank.

- Priority: P1, Phase 4. Requirements: FR-INT-006, FR-REP-005.
- The view shows per-criterion scores and does not compute a hire recommendation.

## Practical and advanced work

### US-070 Troubleshoot a Linux environment

**As a** Candidate, **I can** investigate a prepared Linux workspace **so that** the assessment measures diagnosis rather than a multiple-choice memory of commands.

- Priority: P0, Phase 2. Requirements: FR-SBX-005, FR-SBX-006, FR-EVAL-009.
- The workspace has no platform cloud credentials and no Docker socket.
- Egress is default deny except destinations the challenge declares, and those declarations are reviewed as part of the challenge.
- Scoring uses evidence collected by the trusted evaluator, not a script the candidate can rewrite.

### US-071 Complete a Kubernetes task on a dedicated environment

**As a** Candidate, **I can** work against a Kubernetes environment that is mine for the attempt **so that** cluster-scoped tasks do not share state with another candidate.

- Priority: P1, Phase 3. Requirements: FR-SBX-009.
- The provider implements the same lifecycle as the container provider.
- Destruction removes the dedicated resources even if the worker that created them is gone.

### US-072 Author a challenge in Git

**As a** Challenge Author, **I can** validate a challenge package locally and import it **so that** challenge content can be reviewed like code.

- Priority: P0, Phase 3. Requirements: FR-CHAL-030, FR-CHAL-031, FR-CHAL-032.
- The schema rejects a package that omits the type or the criteria.
- A candidate export of the package does not contain `solutions/` or `tests/`.

## Privacy and oversight

### US-080 Export my data

**As a** Candidate, **I can** export the personal data and results the organization holds about me **so that** I can exercise access rights.

- Priority: P0, Phase 1. Requirements: FR-CAND-008, FR-PRIV-003.
- The export includes profile, assignments, submitted answers, and published scores.
- The export excludes other candidates, hidden tests, and other organizations.
- The export action is audited.

### US-081 Ask for deletion

**As a** Candidate, **I can** have my personal data deleted **so that** retention does not keep it indefinitely.

- Priority: P0, Phase 1. Requirements: FR-CAND-009, FR-PRIV-004.
- An Organization Administrator can run deletion, subject to legal hold.
- After deletion, the profile no longer resolves by email search.
- Audit retains a non-identifying deletion event.

### US-082 Know when I am being observed

**As a** Candidate, **I can** see that an interviewer is observing the session **so that** observation is not covert.

- Priority: P0, Phase 4. Requirements: FR-WORK-011, FR-INT-007, FR-PRIV-006.
- Observation cannot start until the candidate-facing banner is part of the session state.
- The observer's identity is visible to the candidate.
- The observation start and stop are audited.

### US-083 Treat an AI suggestion as advice

**As an** Interviewer, **I can** read an AI-suggested comment **so that** I can decide the official score myself.

- Priority: P2, Phase 4. Requirements: FR-EVAL-011, FR-PRIV-007.
- The suggested score is stored as advisory.
- The official criterion score does not change until the interviewer saves a manual score.
- The report does not label the AI suggestion as the organization's decision.

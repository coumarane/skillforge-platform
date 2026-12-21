# UAT acceptance checklist (Phase 1)

This checklist is for the owner's browser walkthrough of the Phase 1 exit criteria in [IMPLEMENTATION_ROADMAP.md](../product/IMPLEMENTATION_ROADMAP.md). It uses only synthetic data. Record each result in the last column (pass, fail, or a note). A failed step is reported; it is not a reason to skip the next one.

Automated evidence for the same criteria (API and integration tests, Playwright, axe) is listed in [SKILLFORGE_PHASE1_COMPLETION.md](../reports/SKILLFORGE_PHASE1_COMPLETION.md). This walkthrough is the "owner has seen the examination flow in a browser" criterion and a check that the screens match the stories.

## 1. Start the environment

From a clean worktree with Docker running:

```sh
cd apps/api && uv sync --locked && cd ../web && npm ci && cd ../..
python3.13 scripts/dev/uat.py
```

The script starts a private Compose stack for this worktree, migrates, seeds the demo organizations and staff, and then creates through the API:

| Data | Detail |
| --- | --- |
| Challenges | "HTTP status for a missing resource" (single choice) and "Incident write-up" (scenario, two rubric rows) |
| Assessment template | "Backend screen (UAT)": both items, weights 1 and 2, 60 minutes |
| Event | "Backend screen, December (UAT)", open for seven days |
| Morgan Example | Submitted, scored, report published |
| Sam Placeholder | Submitted, waiting for rubric scores |
| Alex Sample | Started, one answer saved, not submitted |
| Jordan Fictional | Invited, not started. The script prints the single-use exam link |

All names are invented and every address ends in `@example.test`. The script prints the web URL and the Mailpit URL. Leave it running; Ctrl-C stops the servers.

Accounts: `python3.13 scripts/dev/environment.py accounts` prints the staff accounts and the shared local password. `python3.13 scripts/dev/environment.py otp` prints the platform administrator's current one-time code.

**Fixed password and your own administrator (optional).** Without extra setup, each new stack gets a new random password. To keep one password, and to sign in with your own address, create `~/.config/skillforge/dev-accounts.json` **outside the repository**:

```json
{"password": "choose-a-local-password", "administrator": {"email": "you@example.com", "name": "Your Name"}}
```

Both keys are optional. The password must be at least 8 characters, and it applies to every local account, including yours. The administrator becomes Organization Administrator in Acme. To use another location, set `SKILLFORGE_DEV_ACCOUNTS` to the file's path. The scripts refuse a file inside the repository, so a personal address or password is never committed.

- A new stack (`uat.py`, or `environment.py start`) uses the file right away.
- On an existing stack, `environment.py start` re-applies the file to Keycloak and keeps the existing account ids. Then run `serve` again to link a new administrator.
- These accounts exist only in local stacks.

| Account | Role |
| --- | --- |
| `admin@acme.test` | Organization Administrator in Acme, and member of Globex Research |
| `author@acme.test` | Challenge Author |
| `recruiter@acme.test` | Recruiter |
| `interviewer@acme.test` | Interviewer |
| `auditor@acme.test` | Auditor |
| `platform@skillforge.test` | Platform Administrator (password and one-time code) |

**Reset:** stop the script, run `python3.13 scripts/dev/environment.py cleanup`, then run `uat.py` again. Cleanup deletes this worktree's containers and volumes only.

Use a private browser window per account, or sign out between accounts. Candidate links must be opened in a window with no staff session.

## 2. Walkthrough

### Identity and organizations

| # | Story | Steps | Expected | Result |
| --- | --- | --- | --- | --- |
| 1 | US-001 | Open the web URL. Choose sign in. Enter `admin@acme.test` with a wrong password, then the right one. | Keycloak rejects the wrong password. The right one lands on the Acme overview. Developer tools show no tokens in local or session storage; the session cookie is HTTP-only. | |
| 2 | US-001 | Sign out. Open `/api/v1/me` in the same window. | The response is 401. | |
| 3 | US-002 | Sign in as `admin@acme.test`. Use the organization switcher in the sidebar to choose Globex Research. | The switcher lists Acme and Globex only. After switching, the challenge and candidate lists show no Acme data. | |
| 4 | US-002 | While in Globex, paste the URL of an Acme challenge or candidate (copy it from step 3 before switching). | "Not found". Nothing from Acme is shown. | |
| 5 | US-003 | Sign in as `platform@skillforge.test` with the password, then the one-time code. | Password alone stops at the code form. With the code, sign-in completes. | |
| 6 | US-003 | (Limitation) Organization lifecycle and break-glass have API routes and tests but no screen in Phase 1. | Record "API only". Evidence: `apps/api/tests/integration/test_platform.py`. | |

### Organization administration

| # | Story | Steps | Expected | Result |
| --- | --- | --- | --- | --- |
| 7 | US-010 | As admin, open Settings, then Members. Invite a colleague with the Interviewer role. | The accept link is shown once. Platform Administrator is not offered as a role. | |
| 8 | US-010 | Suspend a member, then open the audit log. | The member shows as suspended. The audit log lists the invitation and the suspension. | |
| 9 | US-012 | Open Settings. Read the retention section. | It says automatic deletion is off and no period is pre-filled. | |
| 10 | US-012 | Tick automatic deletion, leave the period empty, save. Then enter 30 and save. Then untick and save. | The warning "Deletion cannot be undone" appears. Saving without a period shows an error. With 30 it saves and says deletion is on. Unticking turns it off. The audit log shows each change. | |
| 11 | US-012 | Open Candidates. Place a legal hold on Sam Placeholder, then release it. | The hold column changes each time, and both actions appear in the audit log. | |

### Authoring

| # | Story | Steps | Expected | Result |
| --- | --- | --- | --- | --- |
| 12 | US-020 | As `author@acme.test`, create a single-choice challenge whose instructions contain `**bold**`. Then try instructions containing `<b>x</b>`. | The Markdown version saves and renders bold. The raw HTML version is refused with an explanation (raw HTML is not allowed). | |
| 13 | US-021 | Publish the new challenge. Try to edit it. | The editor is read-only for the published version. Creating a new version gives an editable draft; the published version is unchanged. | |
| 14 | US-024 | Open the seeded "Incident write-up". | It shows two rubric rows with weights 2 and 1. | |

### Assessments and invitations

| # | Story | Steps | Expected | Result |
| --- | --- | --- | --- | --- |
| 15 | US-030 | As `recruiter@acme.test`, open Events, then the template "Backend screen (UAT)". | Two items with weights 1 and 2. Only published versions can be added. | |
| 16 | US-031 | Create an event from that template whose window starts tomorrow. Invite yourself at any `@example.test` address and open the mail in Mailpit. | Opening the link before the window does not start an attempt; the page explains it could not be opened. | |
| 17 | US-032 | Open the seeded event. Invite `uat.candidate@example.test`. Open Mailpit. | The mail names Acme and the assessment, gives a single-use link, and states no retention period (deletion is off). | |
| 18 | US-032 | Open the link in a fresh window, then open it again in another fresh window. | The first opens the exam. The second is refused. | |
| 19 | US-034 | On the event, give `uat.candidate@example.test` an accommodation of 600 seconds. Refresh the candidate's exam. | The remaining time grows by about ten minutes. | |

### Examination

| # | Story | Steps | Expected | Result |
| --- | --- | --- | --- | --- |
| 20 | US-040 | In the candidate window, answer the choice item and type an answer to the scenario. Refresh. | Both answers and the remaining time survive the refresh. | |
| 21 | US-040 | Open the same exam in a second tab, change an answer in each, and save. | The stale tab shows "This answer was updated in another tab" rather than silently overwriting. | |
| 22 | US-041 | Submit. Confirm in the dialog. Try to submit again. | Submission needs an explicit confirmation. Afterwards the exam is read-only. A second submit does not create a second attempt. | |
| 23 | — | Open Jordan Fictional's link (printed by the script) on a phone-sized window (375 px wide). | The exam fits without sideways scrolling. | |

### Scoring and reporting

| # | Story | Steps | Expected | Result |
| --- | --- | --- | --- | --- |
| 24 | US-060 | As `interviewer@acme.test`, open Reports and then Morgan Example. | The choice item shows its automatic score, maximum, strategy and strategy version. | |
| 25 | US-061 | Open Sam Placeholder. Score one rubric row. Then score the other. | "Publish report" stays disabled until both rows are scored. The score records the reviewer. | |
| 26 | US-062 | As recruiter, publish Sam's report. Download the CSV. | The CSV totals match the screen and contain no answer key. | |
| 27 | US-062 | In the candidate window from step 22, open the report link before and after publishing that candidate's report. | Before: "not published yet". After: the candidate's own scores and the statement that a person decides employment outcomes. | |

### Privacy and oversight

| # | Story | Steps | Expected | Result |
| --- | --- | --- | --- | --- |
| 28 | US-080 | As admin, open Candidates and export Morgan Example. As Morgan's candidate session (or step 27's), use "Export my data". | The file has the profile, assignment, answers and published scores; no other candidate and no answer key. The export is in the audit log. | |
| 29 | US-081 | As admin, delete Alex Sample from the Candidates screen and confirm. Search for `alex.sample@example.test`. | The candidate no longer resolves by email. The audit log has a deletion event without the name or email. | |
| 30 | US-004 | Sign in as `auditor@acme.test`. Open the audit log and choose "Verify chain". Try to open a report's scoring screen. | Events are listed and the chain verifies. The auditor cannot read submitted answers or answer keys. | |

## 3. Exit criteria covered by automated tests only

| Criterion | Evidence |
| --- | --- |
| Organization B cannot read A's candidate, challenge or attempt by id | Cross-tenant tests in `apps/api/tests/integration/` (for example `test_candidates.py`, `test_challenge_list.py`, `test_authorization_matrix.py`) and `scripts/dev/smoke-isolation.py`; step 4 shows the browser side |
| A published challenge version cannot be updated in place | `apps/api/tests/integration/test_review_publish.py` (database triggers); step 13 shows the screen |
| A submission after the server deadline is rejected | `apps/api/tests/integration/test_deadline_accommodation.py` |
| CI is green | Required checks `api`, `web` and `quality` on `main` |

## 4. Sign-off

| Item | Value |
| --- | --- |
| Commit tested | |
| Date | |
| Steps passed / failed | |
| Owner decision | Accept / accept with follow-ups / reject |

The walkthrough does not establish production readiness. Production needs the items listed as open in the completion report.

# Frontend architecture

| | |
| --- | --- |
| Status | Phase 1 in progress. Sign-in (E2-03), the design system (E10-01), the staff shell (E10-02), the member screens (E10-03), the challenge editor (E10-04), the template and event screens (E10-05), the candidate examination shell (E10-06), the rubric and report screens (E10-07) and the audit and export screens (E10-08) are implemented. |
| Version | 0.4.0 |
| Date | 2026-12-19 |

The web application is Next.js App Router, React 19, TypeScript strict, Tailwind CSS, and shadcn/ui. It is a client of the API, not a place where authorization decisions are made.

## 1. Boundaries

```mermaid
flowchart LR
  browser[Browser]
  next[Next.js server]
  api[FastAPI]
  browser -->|same-origin cookie| next
  next -->|server-side session lookup or proxy| api
```

Proposed request path: the browser talks only to the Next.js origin. Route handlers proxy `/api/v1/*` to FastAPI and attach the session. This keeps the API off the public internet in deployments that want that, and it avoids exposing an access token to client JavaScript.

Alternative, acceptable if documented in an ADR amendment: the browser calls FastAPI on the same site with the session cookie directly, and Next.js does not proxy. That saves a hop and makes streaming simpler. Phase 1 can choose it if the proxy complicates uploads. The constraint that does not move: no access token in `localStorage`.

WebSocket connections in Phase 2 go to the API or a thin realtime process. The browser obtains a single-use ticket from a same-origin route, then upgrades. The ticket is not a session cookie pasted into a query string that ends up in access logs. The gateway logs the workspace id, not the ticket.

## 2. Route groups

Five layouts, five route groups. They do not share a navigation component that reveals staff links to candidates.

| Group | Path | Who |
| --- | --- | --- |
| Platform | `/platform` | Platform Administrator |
| Organization | `/orgs/[slug]/settings` | Organization Administrator |
| Author | `/orgs/[slug]/challenges` | Challenge Author |
| Interview | `/orgs/[slug]/events` | Recruiter, Interviewer |
| Exam | `/exam/[attemptId]` | Candidate |

The exam layout has no organization switcher, no member list, and no link to the challenge library. It shows the assessment name, the deadline, progress, and the item.

Staff routes call `GET /api/v1/me` and redirect to sign-in when the session is missing. The exam route accepts either a staff preview session with `challenges.write` or a candidate session scoped to that attempt. Preview is visually badged "Preview — not scored".

### Staff shell (implemented)

| Path | Renders |
| --- | --- |
| `/sign-in` | The sign-in page. `returnTo` (same-origin path only, `lib/navigation.ts` `safeReturnPath`, mirroring the API) and `login_error` come from the query. The OIDC callback sends failures here. |
| `/` | No workspace of its own. A staff session with an active organization goes to `/orgs/<slug>`. Two or more memberships and none active: the organization picker. A candidate session: the candidate notice. No membership: "No organization". |
| `/orgs/[slug]/…` | `app/orgs/[slug]/layout.tsx` wraps every page in `StaffShell` (`components/staff-shell.tsx`). |

`proxy.ts` (Next 16's renamed middleware) runs on `/` and `/orgs/*`. With no `sf_session` cookie it redirects to `/sign-in?returnTo=<path>` before anything renders. It does not validate the cookie. The shell still calls `GET /api/v1/me`, and a 401 there also redirects to sign-in.

`StaffShell` decides with `shellAccess()` in `lib/session.ts`, in this order:

1. A candidate session gets the candidate notice: no navigation, no organization name, no page content.
2. No staff membership: "No organization".
3. A slug the user is not a member of: "Page not found", with no navigation. A foreign organization and a missing one look the same.
4. A slug of another of the user's organizations: "Open <name>?", which switches through `POST /me/organization` and reloads the same path.
5. The active organization: the shell.

The shell is a sidebar (an organization switcher, navigation, then the user's name, theme toggle and sign out). Below `lg`, it collapses to a top bar with a **Menu** dialog. The switcher is a dialog listing the memberships, and is shown only with two or more. Switching reloads the page so no state from the previous organization survives.

Navigation comes from `NAVIGATION` in `lib/navigation.ts`. An item is shown when the user holds any of its permissions in the active organization, as returned by `/me`:

| Item | Path | Shown with any of |
| --- | --- | --- |
| Overview | `/orgs/[slug]` | every staff member |
| Challenges | `/challenges` | `challenges.read` |
| Assessments | `/events` | `assessments.read` |
| Candidates | `/candidates` | `candidates.read` |
| Reports | `/reports` | `reports.read`, `assessments.score` |
| Members | `/settings/members` | `org.members.manage` |
| Teams | `/settings/teams` | `org.teams.manage` |
| Settings | `/settings` | `org.settings.manage`, `org.branding.manage`, `org.retention.manage` |
| Audit log | `/audit` | `org.audit.read` |

Opening an item's path without its permission renders "Page not found" inside the shell. `lib/navigation.test.ts` reads the role table from `apps/api/src/skillforge/permissions.py`, so changing a role's permissions without reviewing this table fails a test.

The overview links to the user's areas and, for a role holding every permission the steps need, shows the quick assessment (question, event, invitation, report). Members (`/orgs/[slug]/settings/members`) lists staff, sends invitations, changes roles, suspends, reactivates and removes members. The accept link is shown once. Teams (`/orgs/[slug]/settings/teams`) lists teams, creates a team, and adds an active member of the same organization. `/staff/invite` reads the token from the query, holds it in session storage, posts it to `POST /auth/login:invitation`, and strips it from the address bar. Challenges (`/orgs/[slug]/challenges`) lists the library, drafts a Phase 1 item, saves a draft, submits a draft for review, publishes, archives a published version, drafts a new version of the same challenge, duplicates a challenge into a new draft, records prerequisites on a draft or in-review version, sets named rubric criteria and confidential notes on a free-text or scenario draft, chooses all-or-nothing or proportional scoring for a multiple-choice draft, sets difficulty, duration, skills, tags and category on create, saves version metadata on a draft, lists and creates categories, uploads public or confidential assets, and shows a candidate preview that renders sanitized Markdown, lists public assets and omits confidential assets, criterion notes, author notes and the answer key. A new version and a duplicate both leave the published source unchanged. A published version cannot change prerequisites. Assessments (`/orgs/[slug]/events`) lists templates and events. A recruiter can create a template, edit a draft template's title, duration, pass threshold, order and policy text, add published items as mandatory or optional, see completion counts, open a window as asynchronous or live, invite one or several candidates, record an accommodation, reschedule, cancel or close an event, and see assignment status. The invitation token is not shown on that screen; the examination link arrives by mail. The examination shell (`/exam/invite`, then `/exam/[attemptId]`) redeems the invitation, restores drafts and the server deadline after refresh, renders instructions and option Markdown as sanitized HTML, lists and downloads public assets for the current item, lets a candidate export their own data, autosaves, and asks for confirmation before submit. An expired attempt cannot submit. After submit the candidate can open `/exam/[attemptId]/report` for the published snapshot. Reports (`/orgs/[slug]/reports`) lists events and assignments. An interviewer sees automated criterion scores with the strategy, strategy version and evidence, then scores free text against each rubric row, and can add a follow-up note that stays off the official score. A recruiter with monitor can read those notes. Publish stays disabled until every required rubric row has a score. Candidates (`/orgs/[slug]/candidates`) lists candidates. A session with `candidates.write` can create a profile, update display name and job position, and withdraw or archive a candidate. Export appears only when the session holds `candidates.export`. Hold and release appear only when the session holds `candidates.delete`. Deletion is not on this screen. Positions (`/orgs/[slug]/candidates/positions`) lists job positions. A session with `candidates.write` can create a position. Audit log (`/orgs/[slug]/audit`) filters by action and time and can verify the hash chain. An auditor sees the audit log and does not receive a control that fetches submission bodies. Settings (`/orgs/[slug]/settings`) lets an Organization Administrator read and save retention days, region, invitation lifetime, quotas, the privacy notice URL and the staff-only purpose note through `PATCH /organizations/{id}`. The note is labeled as not legal advice. A stale `version` reloads the stored values. Branding UI stays deferred. The platform group (`/platform`) is not built.

## 3. Design system

Visual direction: a dense engineering tool. Neutral surfaces, one accent, readable monospace for ids and deadlines, generous focus rings. The system font stack is used; no web font is downloaded.

### Tokens and themes

Tokens are CSS custom properties in `apps/web/app/globals.css`. Light and dark define the same names, and Tailwind exposes them as semantic utilities (`bg-surface`, `text-muted`, `border-border-strong`, `bg-accent`, and so on). Components use only these utilities, never raw palette colors.

| Token | Use |
| --- | --- |
| `background`, `surface`, `surface-muted` | Page, panel and inset backgrounds |
| `foreground`, `muted` | Body text and secondary text |
| `border`, `border-strong` | Separators; control borders (3:1 against surfaces) |
| `accent`, `ring` | Primary actions and focus rings |
| `danger` | Destructive confirmation and errors |
| `warning` | Deadline under five minutes, failed evaluation |
| `success` | Saved, published, passed public test |
| `info` | Neutral notices |
| `*-subtle` | Background of a status badge or callout of that tone |
| `inverse` | The sign-in brand panel |

`lib/tokens.test.ts` parses the stylesheet and fails if the two themes define different names or if a text pair falls below 4.5:1 (3:1 for focus rings and control borders).

The theme preference is System, Light or Dark. It is stored in `localStorage` under `sf-theme` (System removes the key) and applied as `<html data-theme>` by an inline script before first paint, so there is no flash. The `dark:` variant targets `data-theme="dark"`. The toggle is a native radio group.

### Components

Components live in `apps/web/components/ui/`. They follow shadcn/ui: copied into the repository, built on Radix where behavior is hard (the dialog), styled with Tailwind, composed with `cn()`. Do not wrap every one in a second abstraction "for later".

| Component | Notes |
| --- | --- |
| `Button`, `buttonVariants` | primary, secondary, ghost, danger. `pending` shows a spinner and ignores activation without dropping focus. Use `buttonVariants()` on a link that looks like a button. |
| `Input`, `Textarea`, `Select`, `Checkbox`, `Radio` | Native controls with token styling |
| `Field` | Label, hint and error for one control; sets `id`, `aria-describedby` and `aria-invalid` |
| `Card`, `CardHeader`, `CardBody` | Panels |
| `StatusBadge`, `Callout` | Status is a word plus an icon whose shape differs per tone, never a colored dot alone. A danger callout is `role="alert"`. |
| `Dialog`, `ConfirmDialog` | Radix Dialog. Focus moves in, Tab is trapped, Escape closes, focus returns to the opener. `ConfirmDialog` is for final submit, publish and cancel event; it stays open while the action runs and when it fails. |
| `Toaster`, `notify` | Sonner. Error toasts show the problem's correlation id. |
| `EmptyState`, `ErrorState`, `Skeleton` | One action at most; the error state shows the correlation id and an optional retry. Mark a loading region `aria-busy`. |
| `DataTable` | First list-screen table. Caption is screen-reader only. When `onRowActivate` is set, a row is reachable with Tab and activates with Enter or Space. Status stays in text. |

Typography and spacing use Tailwind's scale only. No one-off pixel margins unless a component's alignment requires it.

## 4. Data fetching

TanStack Query is the server-state cache. Query keys start with the organization slug or the attempt id so a switch of organization drops the cache.

Mutations that must not double-fire (start attempt, submit, publish, redeem invitation) send an `Idempotency-Key`. The client generates a UUID v7 per user action and reuses it on retry of that action. `lib/api.ts` holds the key for a method, path and body until that request succeeds, then drops it so the next action gets a new key.

Forms use React Hook Form and Zod. The Zod schema for a challenge config is the client-side mirror of the API schema. The server remains the authority. A 422 renders field errors from the problem `errors` extension.

Autosave for an item draft:

- Debounce 500 ms after typing.
- `PUT` with `draftVersion`.
- On 409, refetch and show "This answer was updated in another tab" with the server copy. Do not overwrite silently.
- Show "Saving", "Saved", or "Offline — retrying".

The deadline component reads `serverDeadlineAt` and `serverNow` from the attempt query. It interpolates locally between polls and resyncs every 15 seconds and on window focus. If the local interpolation and the server disagree by more than 2 seconds, the server wins immediately.

## 5. Phase 1 screens

| Screen | Done when |
| --- | --- |
| Sign in | OIDC redirect and error state |
| Organization picker | Shown only when the user has two or more memberships |
| Members | List, invite, suspend. Implemented: invite, role change, suspend, reactivate, remove, revoke invitation, and `/staff/invite`. |
| Challenge list and editor | Implemented: list, draft, save, publish, named rubric criteria, multiple-choice scoring, and candidate preview without the answer key or confidential notes. |
| Template builder | Implemented: create a template, add published versions, set weights and duration, and show completion counts without a ranking. |
| Event board | Implemented: open a window as asynchronous or live, invite one or several candidates, record an accommodation, reschedule, cancel, close, and show assignment status. The invitation token is not shown. |
| Exam | Implemented: redeem, navigate items, list and download public assets, autosave, countdown from the server deadline, confirm submit, refuse submit after expiry. |
| Scoring | Implemented: automated criterion scores with strategy and evidence, a rubric form per manual criterion, follow-up notes that stay off the official score, and a publisher choice of which official comments to include. Publish stays disabled until the rubric is complete. |
| Report | Implemented: publish gate, descriptive skill listings, included comments, and candidate read-only view of the published snapshot. |
| Audit | Implemented: filter by action and time, verify the chain. The auditor screen has no submission export. |

Phase 1 does not mount Monaco, xterm.js, React Flow, or Recharts. Adding the dependencies before the screens exist creates an unused attack and maintenance surface. Phase 2 adds Monaco and xterm.js on the exam route only, lazy-loaded. Phase 3 adds React Flow for diagrams. Phase 4 adds Recharts for the skill radar.

## 6. Accessibility and internationalization

Target: WCAG 2.2 AA. Practical rules for implementation:

- Every control has an accessible name.
- Focus moves to the dialog and returns to the invoker.
- The countdown has a text alternative and does not rely on color when time is short.
- Hit targets are at least 24 by 24 CSS pixels.
- Reduced motion is respected for non-essential animation.

Strings live in a message module even though Phase 1 has only English. Dates and times render in the user's locale and always display the timezone abbreviation. Deadlines are absolute as well as relative: "42 minutes · ends 18:30 CET".

## 7. Security-relevant UI rules

- Do not render Markdown with `dangerouslySetInnerHTML`. The examination shell and the author preview render stored Markdown with `react-markdown`, `skipHtml` and `rehype-sanitize`.
- Do not put the invitation token in a client log, analytics event, or error report. Strip query parameters named `token` from any telemetry.
- Staff UI hides buttons the user cannot use, and the API still enforces the permission. Hidden is not the control.
- The exam UI does not receive the challenge config object. It receives the public DTO. A test should fail if `correctOptionIds` appears in the exam page's network payload.

## 8. Testing

- Vitest and Testing Library for components that contain logic: dialog focus handling, field wiring, theme persistence, token contrast, data table row activation, the Members screen, the staff invitation landing, deadline interpolation, the Markdown sanitizer, and the examination shell (draft restore, confirm submit, expired submit, sanitized instructions, candidate self-export). Run `npm test` in `apps/web`.
- Playwright for US-032 through US-062's browser path, as backlog E11-02. The suite lives in `apps/web/e2e/` and reads the invitation link from Mailpit.
- Visual regression is optional and not a Phase 1 exit criterion.

Browser verification for any behavior change is a manual pass in the running app plus the automated path above. A single screenshot is not verification.

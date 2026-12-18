# Frontend architecture

| | |
| --- | --- |
| Status | Phase 0 baseline. No UI is implemented. |
| Version | 0.1.0 |
| Date | 2026-12-17 |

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

## 3. Design system

Visual direction: a dense engineering tool. Neutral surfaces, one accent, readable monospace for ids and deadlines, generous focus rings.

| Token | Use |
| --- | --- |
| Surface | Page and panel backgrounds, light and dark |
| Border | Separators, not shadows stacked on shadows |
| Accent | Primary actions |
| Danger | Destructive confirmation only |
| Warning | Deadline under five minutes, failed evaluation |
| Success | Saved, published, passed public test |

Status is always a word plus a color. "Expired" is not a red dot alone.

Components to establish in E10-01 before feature screens multiply:

- Button, input, select, textarea, checkbox.
- Dialog for confirmation, including final submit and cancel event.
- Toast for save success and for errors, with the correlation id available in the error toast's details.
- Empty state with one action.
- Skeleton or pending state on every data region.
- Data table with keyboard row activation.

shadcn/ui is the starting point. Components are copied into the repository, so we own the markup. Do not wrap every one in a second abstraction "for later".

Typography and spacing use Tailwind's scale only. No one-off pixel margins unless a component's alignment requires it.

## 4. Data fetching

TanStack Query is the server-state cache. Query keys start with the organization slug or the attempt id so a switch of organization drops the cache.

Mutations that must not double-fire (start attempt, submit, publish, redeem invitation) send an `Idempotency-Key`. The client generates a UUID v7 per user action and reuses it on retry of that action.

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
| Members | List, invite, suspend |
| Challenge list and editor | Draft and publish a single-choice and a free-text item |
| Template builder | Add published versions, set weights and duration |
| Event board | Window, invitations, status |
| Exam | Navigate items, autosave, countdown, confirm submit |
| Scoring | Rubric form per criterion |
| Report | Publish gate and candidate read-only view |
| Audit | Filter by action and time |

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

- Do not render Markdown with `dangerouslySetInnerHTML` unless the HTML was sanitized. Prefer `react-markdown` with `rehype-sanitize`.
- Do not put the invitation token in a client log, analytics event, or error report. Strip query parameters named `token` from any telemetry.
- Staff UI hides buttons the user cannot use, and the API still enforces the permission. Hidden is not the control.
- The exam UI does not receive the challenge config object. It receives the public DTO. A test should fail if `correctOptionIds` appears in the exam page's network payload.

## 8. Testing

- Vitest and Testing Library for components that contain logic: deadline interpolation, autosave conflict, publish-button disabled state.
- Playwright for US-032 through US-062's browser path, as backlog E11-02.
- Visual regression is optional and not a Phase 1 exit criterion.

Browser verification for any behavior change is a manual pass in the running app plus the automated path above. A single screenshot is not verification.

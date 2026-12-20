import { cleanup, render, screen } from "@testing-library/react";
import type { AnchorHTMLAttributes } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/components/query-provider";
import { StaffSessionContext, type Me } from "@/lib/session";

vi.mock("next/navigation", () => ({ useParams: () => ({ attemptId: "att-1" }) }));
vi.mock("next/link", () => ({
  default: ({ href, children, ...props }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

const { ScoringScreen } = await import("./scoring-screen");

const acme = { organizationId: "o-acme", slug: "acme", name: "Acme", roles: ["interviewer"] };
const me: Me = {
  userId: "u-interviewer",
  email: "interviewer@acme.test",
  displayName: "Ivy Interviewer",
  organizationId: acme.organizationId,
  activeOrganization: acme,
  memberships: [acme],
  candidateId: null,
  permissions: ["assessments.score", "assessments.monitor", "reports.read", "reports.publish"],
};

afterEach(cleanup);

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

const attempt = {
  id: "att-1",
  state: "submitted",
  items: [
    {
      id: "item-1",
      title: "Incident write-up",
      type: "free_text",
      instructionsMarkdown: "## Failure\n\nDescribe **the** failure.\n\n<script>alert(1)</script>\n\n[run](javascript:alert(1))",
      draft: { text: "The deploy rolled out a bad config." },
    },
  ],
};

const evaluations = {
  attemptId: "att-1",
  itemId: "item-1",
  criteria: [{ id: "c-1", key: "clarity", name: "Clarity", maxScore: 5, strategyKey: "manual_rubric", required: true }],
  manualReviews: [],
  evaluations: [],
};

describe("ScoringScreen", () => {
  it("shows the free-text answer and keeps publish disabled until the rubric is complete", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const path = String(input);
      if (path === "/api/v1/attempts/att-1") return json(attempt);
      if (path === "/api/v1/attempts/att-1/items/item-1/evaluations") return json(evaluations);
      if (path === "/api/v1/attempts/att-1/notes") return json({ attemptId: "att-1", data: [] });
      if (path === "/api/v1/attempts/att-1/report") return json({ detail: "not found" }, 404);
      return json({ detail: "not found" }, 404);
    });
    render(
      <QueryProvider>
        <StaffSessionContext.Provider value={{ me, organization: acme, permissions: new Set(me.permissions) }}>
          <ScoringScreen />
        </StaffSessionContext.Provider>
      </QueryProvider>,
    );
    expect(await screen.findByText("The deploy rolled out a bad config.")).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Failure" })).toBeTruthy();
    expect(screen.getByText("the").tagName).toBe("STRONG");
    expect(document.querySelector("script")).toBeNull();
    expect(screen.queryByText(/## Failure/)).toBeNull();
    expect(document.querySelector('a[href^="javascript"]')).toBeNull();
    expect(screen.getByRole("button", { name: "Publish report" })).toHaveProperty("disabled", true);
    expect(screen.getByText("Publish stays disabled until every required rubric row has a score.")).toBeTruthy();
  });

  it("enables publish after the required rubric row is scored", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const path = String(input);
      if (path === "/api/v1/attempts/att-1") return json(attempt);
      if (path === "/api/v1/attempts/att-1/items/item-1/evaluations") {
        return json({
          ...evaluations,
          manualReviews: [{ id: "r-1", criterionId: "c-1", score: 4, comments: "Clear.", official: true }],
        });
      }
      if (path === "/api/v1/attempts/att-1/notes") return json({ attemptId: "att-1", data: [] });
      if (path === "/api/v1/attempts/att-1/report") {
        return json({
          attemptId: "att-1",
          state: "draft",
          snapshot: { scoreTotal: 4, scoreMax: 5, statement: "A person decides.", items: [], skillGroups: [] },
        });
      }
      return json({ detail: "not found" }, 404);
    });
    render(
      <QueryProvider>
        <StaffSessionContext.Provider value={{ me, organization: acme, permissions: new Set(me.permissions) }}>
          <ScoringScreen />
        </StaffSessionContext.Provider>
      </QueryProvider>,
    );
    expect(await screen.findByText("Official: 4 / 5 — Clear.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Publish report" })).toHaveProperty("disabled", false);
    expect(screen.getByText("Include this comment in the published report: Clarity — Clear.")).toBeTruthy();
  });

  it("shows an automated criterion score with strategy and evidence", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const path = String(input);
      if (path === "/api/v1/attempts/att-1") {
        return json({
          id: "att-1",
          state: "evaluated",
          items: [{ id: "item-1", title: "Primary key", type: "single_choice", instructionsMarkdown: "Choose one.", draft: { optionId: "b" } }],
        });
      }
      if (path === "/api/v1/attempts/att-1/items/item-1/evaluations") {
        return json({
          attemptId: "att-1",
          itemId: "item-1",
          criteria: [{ id: "c-1", key: "correctness", name: "Correctness", maxScore: 1, strategyKey: "exact_match", required: true }],
          evaluations: [
            {
              id: "e-1",
              criterionId: "c-1",
              criterionKey: "correctness",
              score: 0,
              maxScore: 1,
              strategyKey: "exact_match",
              strategyVersion: "1",
              state: "succeeded",
              official: true,
              advisory: false,
              attemptNumber: 1,
              evidence: { matched: false },
            },
          ],
          manualReviews: [],
        });
      }
      if (path === "/api/v1/attempts/att-1/notes") return json({ attemptId: "att-1", data: [] });
      if (path === "/api/v1/attempts/att-1/report") return json({ detail: "not found" }, 404);
      return json({ detail: "not found" }, 404);
    });
    render(
      <QueryProvider>
        <StaffSessionContext.Provider value={{ me, organization: acme, permissions: new Set(me.permissions) }}>
          <ScoringScreen />
        </StaffSessionContext.Provider>
      </QueryProvider>,
    );
    expect(await screen.findByText("Automated score: Correctness")).toBeTruthy();
    expect(screen.getByText("Score: 0 / 1")).toBeTruthy();
    expect(screen.getByText("Strategy: exact_match")).toBeTruthy();
    expect(screen.getByText("Strategy version: 1")).toBeTruthy();
    expect(screen.getByText("Evidence: matched: false")).toBeTruthy();
    expect(screen.queryByText(/correctOptionIds/)).toBeNull();
  });

  it("shows follow-up notes separately from the score", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const path = String(input);
      if (path === "/api/v1/attempts/att-1") return json(attempt);
      if (path === "/api/v1/attempts/att-1/items/item-1/evaluations") return json(evaluations);
      if (path === "/api/v1/attempts/att-1/notes") {
        return json({ attemptId: "att-1", data: [{ id: "n-1", body: "Ask about the failed deploy.", createdAt: "2026-12-20T00:00:00Z" }] });
      }
      if (path === "/api/v1/attempts/att-1/report") return json({ detail: "not found" }, 404);
      return json({ detail: "not found" }, 404);
    });
    render(
      <QueryProvider>
        <StaffSessionContext.Provider value={{ me, organization: acme, permissions: new Set(me.permissions) }}>
          <ScoringScreen />
        </StaffSessionContext.Provider>
      </QueryProvider>,
    );
    expect(await screen.findByText("Ask about the failed deploy.")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Add note" })).toBeTruthy();
    expect(screen.getByText("These notes stay separate from the official score. Candidates do not see them.")).toBeTruthy();
  });
});

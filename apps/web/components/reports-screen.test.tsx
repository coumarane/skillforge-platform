import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/components/query-provider";
import { StaffSessionContext, type Me } from "@/lib/session";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));

const { ReportsScreen } = await import("./reports-screen");

const acme = { organizationId: "o-acme", slug: "acme", name: "Acme", roles: ["interviewer"] };
const me: Me = {
  userId: "u-interviewer",
  email: "interviewer@acme.test",
  displayName: "Ivy Interviewer",
  organizationId: acme.organizationId,
  activeOrganization: acme,
  memberships: [acme],
  candidateId: null,
  permissions: ["assessments.read", "assessments.monitor", "reports.read", "assessments.score"],
};

afterEach(cleanup);

function json(body: unknown) {
  return new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } });
}

describe("ReportsScreen", () => {
  it("lists events for scoring", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const path = String(input);
      if (path === "/api/v1/events") {
        return json({
          data: [
            {
              id: "e-1",
              assessmentId: "a-1",
              status: "open",
              windowStart: "2026-12-19T10:00:00+00:00",
              windowEnd: "2026-12-19T12:00:00+00:00",
            },
          ],
        });
      }
      if (path === "/api/v1/assessments") {
        return json({ data: [{ id: "a-1", title: "Backend screen" }] });
      }
      return json({ detail: "not found" });
    });
    render(
      <QueryProvider>
        <StaffSessionContext.Provider value={{ me, organization: acme, permissions: new Set(me.permissions) }}>
          <ReportsScreen />
        </StaffSessionContext.Provider>
      </QueryProvider>,
    );
    expect(await screen.findByRole("cell", { name: "Backend screen" })).toBeTruthy();
  });
});

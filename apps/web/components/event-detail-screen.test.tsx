import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { AnchorHTMLAttributes } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/components/query-provider";
import { StaffSessionContext, type Me } from "@/lib/session";

vi.mock("next/navigation", () => ({ useParams: () => ({ eventId: "evt-1" }) }));
vi.mock("next/link", () => ({
  default: ({ href, children, ...props }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

const { EventDetailScreen } = await import("./event-detail-screen");

const acme = { organizationId: "o-acme", slug: "acme", name: "Acme", roles: ["recruiter"] };
const me: Me = {
  userId: "u-recruiter",
  email: "recruiter@acme.test",
  displayName: "Rick Recruiter",
  organizationId: acme.organizationId,
  activeOrganization: acme,
  memberships: [acme],
  candidateId: null,
  permissions: ["assessments.read", "assessments.invite"],
};

afterEach(cleanup);

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

describe("EventDetailScreen", () => {
  it("invites a candidate without showing the examination token", async () => {
    const user = userEvent.setup();
    const posted: unknown[] = [];
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = String(input);
      if (path === "/api/v1/events/evt-1") {
        return json({
          id: "evt-1",
          assessmentId: "asm-1",
          status: "open",
          mode: "async",
          windowStart: "2026-12-19T10:00:00+00:00",
          windowEnd: "2026-12-19T12:00:00+00:00",
        });
      }
      if (path === "/api/v1/invitations" && init?.method === "POST") {
        posted.push(JSON.parse(String(init.body)));
        return json({ assignmentId: "asg-1", candidateId: "c-1", token: "secret-exam-token" }, 201);
      }
      return json({ detail: "not found" }, 404);
    });
    render(
      <QueryProvider>
        <StaffSessionContext.Provider value={{ me, organization: acme, permissions: new Set(me.permissions) }}>
          <EventDetailScreen />
        </StaffSessionContext.Provider>
      </QueryProvider>,
    );
    await user.type(await screen.findByLabelText("Candidate email"), "pat@example.test");
    await user.click(screen.getByRole("button", { name: "Send invitation" }));
    expect(await screen.findByText("Invitation sent")).toBeTruthy();
    expect(posted).toEqual([{ eventId: "evt-1", email: "pat@example.test" }]);
    expect(document.body.textContent).not.toContain("secret-exam-token");
  });

  it("closes an open event when the session can schedule", async () => {
    const user = userEvent.setup();
    let status = "open";
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = String(input);
      if (path === "/api/v1/events/evt-1") {
        return json({
          id: "evt-1",
          assessmentId: "asm-1",
          status,
          mode: "async",
          windowStart: "2026-12-19T10:00:00+00:00",
          windowEnd: "2026-12-19T12:00:00+00:00",
        });
      }
      if (path === "/api/v1/events/evt-1:close" && init?.method === "POST") {
        status = "closed";
        return json({
          id: "evt-1",
          assessmentId: "asm-1",
          status,
          mode: "async",
          windowStart: "2026-12-19T10:00:00+00:00",
          windowEnd: "2026-12-19T12:00:00+00:00",
        });
      }
      return json({ detail: "not found" }, 404);
    });
    const scheduler = { ...me, permissions: ["assessments.read", "assessments.invite", "assessments.schedule"] };
    render(
      <QueryProvider>
        <StaffSessionContext.Provider value={{ me: scheduler, organization: acme, permissions: new Set(scheduler.permissions) }}>
          <EventDetailScreen />
        </StaffSessionContext.Provider>
      </QueryProvider>,
    );
    await user.click(await screen.findByRole("button", { name: "Close event" }));
    await user.click(screen.getByRole("button", { name: "Close this event?" }));
    expect(await screen.findByText("Closed")).toBeTruthy();
  });
});

import { cleanup, render, screen } from "@testing-library/react";
import type { AnchorHTMLAttributes } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/components/query-provider";
import { StaffSessionContext, type Me } from "@/lib/session";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));
vi.mock("next/link", () => ({
  default: ({ href, children, ...props }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

const { EventsScreen } = await import("./events-screen");

const acme = { organizationId: "o-acme", slug: "acme", name: "Acme", roles: ["recruiter"] };
const me: Me = {
  userId: "u-recruiter",
  email: "recruiter@acme.test",
  displayName: "Rick Recruiter",
  organizationId: acme.organizationId,
  activeOrganization: acme,
  memberships: [acme],
  candidateId: null,
  permissions: ["assessments.read", "assessments.write", "assessments.schedule"],
};

afterEach(cleanup);

function json(body: unknown) {
  return new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } });
}

describe("EventsScreen", () => {
  it("lists templates and events", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const path = String(input);
      if (path === "/api/v1/assessments") {
        return json({ data: [{ id: "a-1", title: "Backend screen", status: "draft", items: [{ id: "i-1" }, { id: "i-2" }] }] });
      }
      if (path === "/api/v1/events") {
        return json({
          data: [
            {
              id: "e-1",
              assessmentId: "a-1",
              status: "open",
              mode: "asynchronous",
              windowStart: "2026-12-19T10:00:00+00:00",
              windowEnd: "2026-12-19T12:00:00+00:00",
            },
          ],
        });
      }
      return json({ detail: "not found" });
    });
    render(
      <QueryProvider>
        <StaffSessionContext.Provider value={{ me, organization: acme, permissions: new Set(me.permissions) }}>
          <EventsScreen />
        </StaffSessionContext.Provider>
      </QueryProvider>,
    );
    expect(await screen.findByRole("cell", { name: "Backend screen" })).toBeTruthy();
    expect(screen.getByRole("cell", { name: "2" })).toBeTruthy();
    expect(screen.getAllByText("Open").length).toBeGreaterThan(0);
  });
});

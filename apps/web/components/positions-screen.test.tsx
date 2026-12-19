import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { AnchorHTMLAttributes } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/components/query-provider";
import { StaffSessionContext, type Me } from "@/lib/session";

vi.mock("next/link", () => ({
  default: ({ href, children, ...props }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

const { PositionsScreen } = await import("./positions-screen");

const acme = { organizationId: "o-acme", slug: "acme", name: "Acme", roles: ["recruiter"] };

function me(permissions: string[]): Me {
  return {
    userId: "u-1",
    email: "recruiter@acme.test",
    displayName: "Rick Recruiter",
    organizationId: acme.organizationId,
    activeOrganization: acme,
    memberships: [acme],
    candidateId: null,
    permissions,
  };
}

afterEach(cleanup);

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

describe("PositionsScreen", () => {
  it("lists positions and lets a writer create one", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = String(input);
      if (path === "/api/v1/positions" && init?.method === "POST") {
        return json({ id: "p-2", title: "Backend engineer", description: "Platform", status: "open" });
      }
      if (path === "/api/v1/positions") {
        return json({ data: [{ id: "p-1", title: "Support engineer", description: "On call", status: "open" }] });
      }
      return json({ detail: "not found" }, 404);
    });
    const recruiter = me(["candidates.read", "candidates.write"]);
    render(
      <QueryProvider>
        <StaffSessionContext.Provider value={{ me: recruiter, organization: acme, permissions: new Set(recruiter.permissions) }}>
          <PositionsScreen />
        </StaffSessionContext.Provider>
      </QueryProvider>,
    );
    expect(await screen.findByRole("cell", { name: "Support engineer" })).toBeTruthy();
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Title"), "Backend engineer");
    await user.click(screen.getByRole("button", { name: "Create position" }));
    await waitFor(() => {
      const post = fetchMock.mock.calls.find((call) => String(call[0]) === "/api/v1/positions" && call[1]?.method === "POST");
      expect(JSON.parse(String(post?.[1]?.body))).toEqual({ title: "Backend engineer", description: "", status: "open" });
    });
  });

  it("hides create when the session can only read candidates", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(json({ data: [] }));
    const interviewer = me(["candidates.read"]);
    render(
      <QueryProvider>
        <StaffSessionContext.Provider value={{ me: interviewer, organization: acme, permissions: new Set(interviewer.permissions) }}>
          <PositionsScreen />
        </StaffSessionContext.Provider>
      </QueryProvider>,
    );
    expect(await screen.findByText("No positions yet")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Create position" })).toBeNull();
  });
});

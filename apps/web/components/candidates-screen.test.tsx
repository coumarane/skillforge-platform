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

const { CandidatesScreen } = await import("./candidates-screen");

const acme = { organizationId: "o-acme", slug: "acme", name: "Acme", roles: ["organization_administrator"] };

function me(permissions: string[], roles: string[]): Me {
  return {
    userId: "u-1",
    email: "admin@acme.test",
    displayName: "Ada Admin",
    organizationId: acme.organizationId,
    activeOrganization: { ...acme, roles },
    memberships: [{ ...acme, roles }],
    candidateId: null,
    permissions,
  };
}

afterEach(cleanup);

function json(body: unknown) {
  return new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } });
}

const listed = { data: [{ id: "c-1", displayName: "Writer Candidate", email: "writer@example.test", status: "active" }] };

describe("CandidatesScreen", () => {
  it("shows export when the session holds candidates.export", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(json(listed));
    const admin = me(["candidates.read", "candidates.export"], ["organization_administrator"]);
    render(
      <QueryProvider>
        <StaffSessionContext.Provider value={{ me: admin, organization: acme, permissions: new Set(admin.permissions) }}>
          <CandidatesScreen />
        </StaffSessionContext.Provider>
      </QueryProvider>,
    );
    expect(await screen.findByRole("cell", { name: "Writer Candidate" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Export" })).toBeTruthy();
  });

  it("hides export when the session can only read candidates", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(json(listed));
    const recruiter = me(["candidates.read"], ["recruiter"]);
    render(
      <QueryProvider>
        <StaffSessionContext.Provider value={{ me: recruiter, organization: acme, permissions: new Set(recruiter.permissions) }}>
          <CandidatesScreen />
        </StaffSessionContext.Provider>
      </QueryProvider>,
    );
    expect(await screen.findByRole("cell", { name: "Writer Candidate" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Export" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Withdraw Writer Candidate" })).toBeNull();
    expect(screen.queryByRole("button", { name: /Delete/ })).toBeNull();
  });

  it("withdraws a candidate when the session holds candidates.write", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = String(input);
      if (path === "/api/v1/candidates") return json(listed);
      if (path === "/api/v1/candidates/c-1:withdraw" && init?.method === "POST") {
        return json({ id: "c-1", displayName: "Writer Candidate", email: "writer@example.test", status: "withdrawn" });
      }
      return json({ detail: "not found" });
    });
    const recruiter = me(["candidates.read", "candidates.write"], ["recruiter"]);
    render(
      <QueryProvider>
        <StaffSessionContext.Provider value={{ me: recruiter, organization: acme, permissions: new Set(recruiter.permissions) }}>
          <CandidatesScreen />
        </StaffSessionContext.Provider>
      </QueryProvider>,
    );
    expect(await screen.findByRole("button", { name: "Withdraw Writer Candidate" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Delete/ })).toBeNull();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Withdraw Writer Candidate" }));
    await user.click(await screen.findByRole("button", { name: "Withdraw" }));
    await waitFor(() => {
      expect(fetchMock.mock.calls.some((call) => String(call[0]) === "/api/v1/candidates/c-1:withdraw")).toBe(true);
    });
  });
});

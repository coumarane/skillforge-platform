import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/components/query-provider";
import { StaffSessionContext, type Me } from "@/lib/session";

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
  });
});

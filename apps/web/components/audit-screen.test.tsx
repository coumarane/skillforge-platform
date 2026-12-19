import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/components/query-provider";
import { StaffSessionContext, type Me } from "@/lib/session";

const { AuditScreen } = await import("./audit-screen");

const acme = { organizationId: "o-acme", slug: "acme", name: "Acme", roles: ["auditor"] };
const me: Me = {
  userId: "u-auditor",
  email: "auditor@acme.test",
  displayName: "Aud Auditor",
  organizationId: acme.organizationId,
  activeOrganization: acme,
  memberships: [acme],
  candidateId: null,
  permissions: ["org.audit.read"],
};

afterEach(cleanup);

function json(body: unknown) {
  return new Response(JSON.stringify(body), { status: 200, headers: { "content-type": "application/json" } });
}

describe("AuditScreen", () => {
  it("lists audit events and offers no submission export control", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const path = String(input);
      if (path.startsWith("/api/v1/audit-events") && !path.includes(":verify")) {
        return json({
          data: [
            {
              id: "ev-1",
              occurredAt: "2026-12-19T12:00:00+00:00",
              actor: { userId: "u-1", displayName: "Ada Admin" },
              action: "candidate.export",
              resourceType: "candidate",
              resourceId: "c-1",
            },
          ],
        });
      }
      return json({ detail: "not found" });
    });
    render(
      <QueryProvider>
        <StaffSessionContext.Provider value={{ me, organization: acme, permissions: new Set(me.permissions) }}>
          <AuditScreen />
        </StaffSessionContext.Provider>
      </QueryProvider>,
    );
    expect(await screen.findByRole("cell", { name: "candidate.export" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /export/i })).toBeNull();
    expect(screen.queryByText(/submission/i)).toBeNull();
    expect(document.body.textContent).not.toContain("payload");
  });
});

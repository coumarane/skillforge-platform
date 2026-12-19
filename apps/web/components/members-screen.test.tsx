import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/components/query-provider";
import { StaffSessionContext, type Me } from "@/lib/session";
import { MembersScreen } from "./members-screen";

const acme = { organizationId: "o-acme", slug: "acme", name: "Acme", roles: ["organization_administrator"] };

const me: Me = {
  userId: "u-admin",
  email: "admin@acme.test",
  displayName: "Ada Admin",
  organizationId: acme.organizationId,
  activeOrganization: acme,
  memberships: [acme],
  candidateId: null,
  permissions: ["org.members.manage"],
};

const members = {
  data: [
    {
      id: "m-admin",
      userId: "u-admin",
      displayName: "Ada Admin",
      email: "admin@acme.test",
      roles: ["organization_administrator"],
      status: "active",
      joinedAt: "2026-12-01T10:00:00+00:00",
    },
    {
      id: "m-rick",
      userId: "u-rick",
      displayName: "Rick Recruiter",
      email: "recruiter@acme.test",
      roles: ["recruiter"],
      status: "active",
      joinedAt: "2026-12-02T10:00:00+00:00",
    },
  ],
  page: { nextCursor: null, limit: 50 },
};

afterEach(cleanup);

function renderScreen() {
  return render(
    <QueryProvider>
      <StaffSessionContext.Provider value={{ me, organization: acme, permissions: new Set(me.permissions) }}>
        <MembersScreen />
      </StaffSessionContext.Provider>
    </QueryProvider>,
  );
}

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

describe("MembersScreen", () => {
  it("lists members and invitations", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const path = String(input);
      if (path.startsWith("/api/v1/members")) return json(members);
      if (path === "/api/v1/member-invitations") {
        return json({
          data: [
            {
              id: "inv-1",
              email: "new@acme.test",
              roles: ["auditor"],
              invitedBy: "u-admin",
              expiresAt: "2026-12-26T10:00:00+00:00",
              status: "pending",
            },
          ],
          page: { nextCursor: null, limit: 50 },
        });
      }
      return json({ detail: "not found" }, 404);
    });

    renderScreen();
    expect(await screen.findByRole("cell", { name: "Rick Recruiter" })).toBeTruthy();
    expect(screen.getByRole("cell", { name: "new@acme.test" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Suspend Ada Admin" })).toBeNull();
  });

  it("creates an invitation and shows the accept link once", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = String(input);
      if (path === "/api/v1/member-invitations" && init?.method === "POST") {
        return json(
          {
            id: "inv-2",
            email: "pat@acme.test",
            roles: ["recruiter"],
            expiresAt: "2026-12-26T10:00:00+00:00",
            acceptUrl: "http://localhost:3000/staff/invite?token=once",
          },
          201,
        );
      }
      if (path.startsWith("/api/v1/members")) return json(members);
      if (path === "/api/v1/member-invitations") return json({ data: [], page: { nextCursor: null, limit: 50 } });
      return json({ detail: "not found" }, 404);
    });

    renderScreen();
    await screen.findByRole("cell", { name: "Rick Recruiter" });
    await user.clear(screen.getByLabelText("Email"));
    await user.type(screen.getByLabelText("Email"), "pat@acme.test");
    await user.click(screen.getByRole("button", { name: "Send invitation" }));

    expect(await screen.findByText("http://localhost:3000/staff/invite?token=once")).toBeTruthy();
    const posted = fetchMock.mock.calls.find((call) => call[1]?.method === "POST");
    expect(posted?.[0]).toBe("/api/v1/member-invitations");
    expect(JSON.parse(String(posted?.[1]?.body))).toEqual({ email: "pat@acme.test", roles: ["recruiter"] });
  });

  it("suspends another member after confirmation", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = String(input);
      if (path === "/api/v1/members/m-rick:suspend" && init?.method === "POST") {
        return json({ ...members.data[1], status: "suspended" });
      }
      if (path.startsWith("/api/v1/members")) return json(members);
      if (path === "/api/v1/member-invitations") return json({ data: [], page: { nextCursor: null, limit: 50 } });
      return json({ detail: "not found" }, 404);
    });

    renderScreen();
    await user.click(await screen.findByRole("button", { name: "Suspend Rick Recruiter" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Suspend" }));
    await waitFor(() => {
      expect(fetchMock.mock.calls.some((call) => String(call[0]) === "/api/v1/members/m-rick:suspend")).toBe(true);
    });
  });
});

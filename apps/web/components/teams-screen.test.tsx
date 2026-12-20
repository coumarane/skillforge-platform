import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/components/query-provider";
import { StaffSessionContext, type Me } from "@/lib/session";
import { TeamsScreen } from "./teams-screen";

const acme = { organizationId: "o-acme", slug: "acme", name: "Acme", roles: ["organization_administrator"] };

const me: Me = {
  userId: "u-admin",
  email: "admin@acme.test",
  displayName: "Ada Admin",
  organizationId: acme.organizationId,
  activeOrganization: acme,
  memberships: [acme],
  candidateId: null,
  permissions: ["org.teams.manage"],
};

const staff = {
  data: [
    { id: "m-admin", displayName: "Ada Admin", status: "active" },
    { id: "m-ivy", displayName: "Ivy Interviewer", status: "active" },
  ],
  page: { nextCursor: null, limit: 50 },
};

afterEach(cleanup);

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

function renderScreen() {
  return render(
    <QueryProvider>
      <StaffSessionContext.Provider value={{ me, organization: acme, permissions: new Set(me.permissions) }}>
        <TeamsScreen />
      </StaffSessionContext.Provider>
    </QueryProvider>,
  );
}

describe("TeamsScreen", () => {
  it("lists teams, creates a team, and adds an active member", async () => {
    let teams = {
      data: [{ id: "t-1", name: "Interview panel", createdAt: "2026-12-01T10:00:00+00:00", updatedAt: "2026-12-01T10:00:00+00:00" }],
      page: { nextCursor: null, limit: 50 },
    };
    let detail = {
      id: "t-1",
      name: "Interview panel",
      createdAt: "2026-12-01T10:00:00+00:00",
      updatedAt: "2026-12-01T10:00:00+00:00",
      members: [] as { membershipId: string; userId: string; displayName: string; status: string }[],
    };
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = String(input);
      if (path === "/api/v1/teams" && (!init || init.method === undefined || init.method === "GET")) return json(teams);
      if (path === "/api/v1/members?status=active") return json(staff);
      if ((path === "/api/v1/teams/t-1" || path === "/api/v1/teams/t-2") && (!init || init.method === undefined || init.method === "GET")) {
        return json(detail);
      }
      if (path === "/api/v1/teams" && init?.method === "POST") {
        const created = {
          id: "t-2",
          name: "Hiring desk",
          createdAt: "2026-12-19T10:00:00+00:00",
          updatedAt: "2026-12-19T10:00:00+00:00",
          members: [],
        };
        teams = { ...teams, data: [...teams.data, { id: created.id, name: created.name, createdAt: created.createdAt, updatedAt: created.updatedAt }] };
        detail = created;
        return json(created, 201);
      }
      if (path === "/api/v1/teams/t-1/members" && init?.method === "POST") {
        detail = {
          ...detail,
          members: [{ membershipId: "m-ivy", userId: "u-ivy", displayName: "Ivy Interviewer", status: "active" }],
        };
        return json(detail);
      }
      return json({ title: "not found" }, 404);
    });

    renderScreen();
    expect(await screen.findByText("Interview panel")).toBeTruthy();
    expect(screen.queryByText("Globex")).toBeNull();
    expect(fetchMock.mock.calls.some((call) => String(call[0]).includes("globex"))).toBe(false);

    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText("Add a member"), "m-ivy");
    await user.click(screen.getByRole("button", { name: "Add member" }));
    await waitFor(() => {
      expect(fetchMock.mock.calls.some((call) => String(call[0]) === "/api/v1/teams/t-1/members")).toBe(true);
    });
    const added = fetchMock.mock.calls.find((call) => String(call[0]) === "/api/v1/teams/t-1/members");
    expect(JSON.parse(String((added?.[1] as RequestInit).body))).toEqual({ membershipId: "m-ivy" });
    expect(await screen.findByText("Ivy Interviewer")).toBeTruthy();

    await user.type(screen.getByLabelText("Team name"), "Hiring desk");
    await user.click(screen.getByRole("button", { name: "Create team" }));
    await waitFor(() => {
      expect(fetchMock.mock.calls.some((call) => (call[1] as RequestInit | undefined)?.method === "POST" && String(call[0]) === "/api/v1/teams")).toBe(
        true,
      );
    });
    const created = fetchMock.mock.calls.find((call) => (call[1] as RequestInit | undefined)?.method === "POST" && String(call[0]) === "/api/v1/teams");
    expect(JSON.parse(String((created?.[1] as RequestInit).body))).toEqual({ name: "Hiring desk" });
    expect(await screen.findByRole("heading", { name: "Hiring desk" })).toBeTruthy();
    expect(screen.getByRole("row", { name: "Open Hiring desk" })).toBeTruthy();
  });
});

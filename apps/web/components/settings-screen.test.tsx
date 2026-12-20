import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/components/query-provider";
import { StaffSessionContext, type Me } from "@/lib/session";
import { SettingsScreen } from "./settings-screen";

const acme = { organizationId: "o-acme", slug: "acme", name: "Acme", roles: ["organization_administrator"] };

const me: Me = {
  userId: "u-admin",
  email: "admin@acme.test",
  displayName: "Ada Admin",
  organizationId: acme.organizationId,
  activeOrganization: acme,
  memberships: [acme],
  candidateId: null,
  permissions: ["org.settings.manage", "org.retention.manage"],
};

const loaded = {
  id: acme.organizationId,
  name: "Acme",
  region: "local",
  retentionDays: 180,
  retentionAutoDelete: false,
  invitationTtlHours: null,
  quotas: { members: 25 },
  privacyNoticeUrl: "",
  lawfulBasisNote: "",
  version: 3,
};

afterEach(cleanup);

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

function renderScreen() {
  return render(
    <QueryProvider>
      <StaffSessionContext.Provider value={{ me, organization: acme, permissions: new Set(me.permissions) }}>
        <SettingsScreen />
      </StaffSessionContext.Provider>
    </QueryProvider>,
  );
}

describe("SettingsScreen", () => {
  it("loads organization settings and saves a new retention period", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = String(input);
      if (path === `/api/v1/organizations/${acme.organizationId}` && (!init || init.method === undefined || init.method === "GET")) {
        return json(loaded);
      }
      if (path === `/api/v1/organizations/${acme.organizationId}` && init?.method === "PATCH") {
        return json({
          ...loaded,
          retentionDays: 90,
          privacyNoticeUrl: "https://acme.example/privacy",
          lawfulBasisNote: "Hiring screen recorded by the controller.",
          version: 4,
        });
      }
      return json({ title: "not found" }, 404);
    });
    renderScreen();
    expect(await screen.findByDisplayValue("180")).toBeTruthy();
    expect(screen.getByDisplayValue("local")).toBeTruthy();
    expect(screen.getByDisplayValue("25")).toBeTruthy();
    const user = userEvent.setup();
    const retention = screen.getByLabelText("Retention days");
    await user.clear(retention);
    await user.type(retention, "90");
    const notice = screen.getByLabelText("Privacy notice URL");
    await user.type(notice, "https://acme.example/privacy");
    const note = screen.getByLabelText("Purpose note");
    await user.type(note, "Hiring screen recorded by the controller.");
    await user.click(screen.getByRole("button", { name: "Save settings" }));
    await waitFor(() => {
      expect(fetchMock.mock.calls.some((call) => (call[1] as RequestInit | undefined)?.method === "PATCH")).toBe(true);
    });
    const patch = fetchMock.mock.calls.find((call) => (call[1] as RequestInit | undefined)?.method === "PATCH");
    expect(JSON.parse(String((patch?.[1] as RequestInit).body))).toMatchObject({
      version: 3,
      retentionDays: 90,
      region: "local",
      privacyNoticeUrl: "https://acme.example/privacy",
      lawfulBasisNote: "Hiring screen recorded by the controller.",
    });
    expect(await screen.findByRole("status")).toBeTruthy();
  });

  it("reloads after a stale version conflict", async () => {
    let reads = 0;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = String(input);
      if (path === `/api/v1/organizations/${acme.organizationId}` && init?.method === "PATCH") {
        return json({ title: "organization version is stale" }, 409);
      }
      if (path === `/api/v1/organizations/${acme.organizationId}`) {
        reads += 1;
        return json(reads === 1 ? loaded : { ...loaded, retentionDays: 200, version: 4 });
      }
      return json({ title: "not found" }, 404);
    });
    renderScreen();
    expect(await screen.findByDisplayValue("180")).toBeTruthy();
    await userEvent.setup().click(screen.getByRole("button", { name: "Save settings" }));
    expect(await screen.findByDisplayValue("200")).toBeTruthy();
  });

  it("sends no retention fields when retention did not change", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (_input, init) =>
      json(init?.method === "PATCH" ? { ...loaded, version: 4 } : loaded),
    );
    renderScreen();
    expect(await screen.findByDisplayValue("180")).toBeTruthy();
    expect(screen.getByText(/Automatic deletion is off/)).toBeTruthy();
    await userEvent.setup().click(screen.getByRole("button", { name: "Save settings" }));
    await waitFor(() => {
      expect(fetchMock.mock.calls.some((call) => (call[1] as RequestInit | undefined)?.method === "PATCH")).toBe(true);
    });
    const patch = fetchMock.mock.calls.find((call) => (call[1] as RequestInit | undefined)?.method === "PATCH");
    const body = JSON.parse(String((patch?.[1] as RequestInit).body));
    expect(body).not.toHaveProperty("retentionDays");
    expect(body).not.toHaveProperty("retentionAutoDelete");
  });

  it("warns before activating automatic deletion and needs a period", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (_input, init) =>
      json(
        init?.method === "PATCH"
          ? { ...loaded, retentionDays: 45, retentionAutoDelete: true, version: 4 }
          : { ...loaded, retentionDays: null },
      ),
    );
    renderScreen();
    const user = userEvent.setup();
    const toggle = await screen.findByLabelText("Delete candidate data automatically after the retention period");
    expect(screen.queryByText("Deletion cannot be undone")).toBeNull();
    await user.click(toggle);
    expect(screen.getByText("Deletion cannot be undone")).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Save settings" }));
    expect(await screen.findByText(/Enter a retention period to turn on automatic deletion/)).toBeTruthy();
    expect(fetchMock.mock.calls.some((call) => (call[1] as RequestInit | undefined)?.method === "PATCH")).toBe(false);
    await user.type(screen.getByLabelText("Retention days"), "45");
    await user.click(screen.getByRole("button", { name: "Save settings" }));
    await waitFor(() => {
      expect(fetchMock.mock.calls.some((call) => (call[1] as RequestInit | undefined)?.method === "PATCH")).toBe(true);
    });
    const patch = fetchMock.mock.calls.find((call) => (call[1] as RequestInit | undefined)?.method === "PATCH");
    expect(JSON.parse(String((patch?.[1] as RequestInit).body))).toMatchObject({ retentionDays: 45, retentionAutoDelete: true });
    expect(await screen.findByText(/Automatic deletion is on/)).toBeTruthy();
  });
});

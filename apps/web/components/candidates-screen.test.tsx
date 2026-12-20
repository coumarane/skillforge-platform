import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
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

const listed = {
  data: [{ id: "c-1", displayName: "Writer Candidate", email: "writer@example.test", jobPositionId: null, status: "active", legalHold: false }],
};
const positions = { data: [{ id: "p-1", title: "Backend engineer" }] };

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
    expect(screen.queryByRole("button", { name: "Create candidate" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Hold Writer Candidate" })).toBeNull();
    expect(screen.queryByRole("button", { name: /Delete/ })).toBeNull();
  });

  it("places and releases a legal hold when the session holds candidates.delete", async () => {
    let held = false;
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = String(input);
      if (path === "/api/v1/candidates") {
        return json({
          data: [{ id: "c-1", displayName: "Writer Candidate", email: "writer@example.test", jobPositionId: null, status: "active", legalHold: held }],
        });
      }
      if (path === "/api/v1/positions") return json(positions);
      if (path === "/api/v1/candidates/c-1:hold" && init?.method === "POST") {
        held = true;
        return json({ candidateId: "c-1", legalHold: true });
      }
      if (path === "/api/v1/candidates/c-1:release-hold" && init?.method === "POST") {
        held = false;
        return json({ candidateId: "c-1", legalHold: false });
      }
      return json({ detail: "not found" });
    });
    const admin = me(["candidates.read", "candidates.write", "candidates.delete"], ["organization_administrator"]);
    render(
      <QueryProvider>
        <StaffSessionContext.Provider value={{ me: admin, organization: acme, permissions: new Set(admin.permissions) }}>
          <CandidatesScreen />
        </StaffSessionContext.Provider>
      </QueryProvider>,
    );
    expect(await screen.findByRole("button", { name: "Hold Writer Candidate" })).toBeTruthy();
    expect(screen.getByRole("cell", { name: "Not held" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Delete/ })).toBeNull();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Hold Writer Candidate" }));
    await user.click(await screen.findByRole("button", { name: "Hold" }));
    await waitFor(() => {
      expect(fetchMock.mock.calls.some((call) => String(call[0]) === "/api/v1/candidates/c-1:hold")).toBe(true);
    });
    expect(await screen.findByRole("button", { name: "Release hold Writer Candidate" })).toBeTruthy();
    expect(screen.getByRole("cell", { name: "On hold" })).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Release hold Writer Candidate" }));
    await user.click(await screen.findByRole("button", { name: "Release hold" }));
    await waitFor(() => {
      expect(fetchMock.mock.calls.some((call) => String(call[0]) === "/api/v1/candidates/c-1:release-hold")).toBe(true);
    });
  });

  it("creates a candidate and edits display name and position", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = String(input);
      if (path === "/api/v1/candidates" && (!init || init.method === undefined || init.method === "GET")) return json(listed);
      if (path === "/api/v1/positions") return json(positions);
      if (path === "/api/v1/candidates" && init?.method === "POST") {
        return json({
          id: "c-2",
          displayName: "Ada Lovelace",
          email: "ada@example.test",
          jobPositionId: "p-1",
          status: "invited",
        });
      }
      if (path === "/api/v1/candidates/c-1" && init?.method === "PATCH") {
        return json({
          id: "c-1",
          displayName: "Ada",
          email: "writer@example.test",
          jobPositionId: "p-1",
          status: "active",
        });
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
    expect(await screen.findByRole("button", { name: "Edit Writer Candidate" })).toBeTruthy();
    expect(screen.getByRole("cell", { name: "Not held" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Hold Writer Candidate" })).toBeNull();
    expect(screen.queryByRole("button", { name: /Delete/ })).toBeNull();
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Email"), "ada@example.test");
    await user.type(screen.getByLabelText("Display name"), "Ada Lovelace");
    await user.selectOptions(screen.getByLabelText("Position"), "p-1");
    await user.click(screen.getByRole("button", { name: "Create candidate" }));
    await waitFor(() => {
      const posted = fetchMock.mock.calls.find((call) => String(call[0]) === "/api/v1/candidates" && call[1]?.method === "POST");
      expect(JSON.parse(String(posted?.[1]?.body))).toEqual({
        email: "ada@example.test",
        displayName: "Ada Lovelace",
        jobPositionId: "p-1",
      });
    });
    await user.click(screen.getByRole("button", { name: "Edit Writer Candidate" }));
    const edit = screen.getByRole("heading", { name: "Edit candidate" }).closest("section");
    expect(edit).toBeTruthy();
    const editScope = within(edit as HTMLElement);
    await user.clear(editScope.getByLabelText("Display name"));
    await user.type(editScope.getByLabelText("Display name"), "Ada");
    await user.selectOptions(editScope.getByLabelText("Position"), "p-1");
    await user.click(editScope.getByRole("button", { name: "Save candidate" }));
    await waitFor(() => {
      const patched = fetchMock.mock.calls.find((call) => String(call[0]) === "/api/v1/candidates/c-1" && call[1]?.method === "PATCH");
      expect(JSON.parse(String(patched?.[1]?.body))).toEqual({ displayName: "Ada", jobPositionId: "p-1" });
    });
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

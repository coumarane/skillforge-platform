import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { AnchorHTMLAttributes } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Me } from "@/lib/session";

const navigation = vi.hoisted(() => ({ pathname: "/orgs/acme" }));
vi.mock("next/navigation", () => ({ usePathname: () => navigation.pathname }));
vi.mock("next/link", () => ({
  default: ({ href, children, ...props }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

const { StaffShell } = await import("./staff-shell");

const acme = { organizationId: "o-acme", slug: "acme", name: "Acme", roles: ["recruiter"] };
const globex = { organizationId: "o-globex", slug: "globex", name: "Globex Research", roles: ["interviewer"] };
const RECRUITER = ["challenges.read", "candidates.read", "assessments.read", "assessments.invite", "reports.read"];

function me(overrides: Partial<Me> = {}): Me {
  return {
    userId: "u-1",
    email: "rick@acme.test",
    displayName: "Rick Recruiter",
    organizationId: acme.organizationId,
    activeOrganization: acme,
    memberships: [acme],
    candidateId: null,
    permissions: RECRUITER,
    ...overrides,
  };
}

function respond(status: number, body: unknown) {
  return vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(body), { status }));
}

function renderShell(slug = "acme") {
  return render(
    <StaffShell slug={slug}>
      <p>Page body</p>
    </StaffShell>,
  );
}

const mainNavigation = () => screen.queryByRole("navigation", { name: "Main" });

beforeEach(() => {
  navigation.pathname = "/orgs/acme";
});
afterEach(cleanup);

describe("StaffShell", () => {
  it("shows the recruiter only the areas the role can open", async () => {
    respond(200, me());
    renderShell();
    const nav = await screen.findByRole("navigation", { name: "Main" });
    const labels = within(nav)
      .getAllByRole("link")
      .map((link) => link.textContent);
    expect(labels).toEqual(["Overview", "Challenges", "Assessments", "Candidates", "Reports"]);
    expect(within(nav).getByRole("link", { name: "Overview" }).getAttribute("aria-current")).toBe("page");
    expect(screen.getByText("Page body")).toBeTruthy();
  });

  it("renders no staff navigation and no page for a candidate session", async () => {
    respond(200, me({ candidateId: "c-1", memberships: [], activeOrganization: null, permissions: ["attempts.take", "reports.read"] }));
    renderShell();
    expect(await screen.findByRole("heading", { name: "This is a candidate session" })).toBeTruthy();
    expect(mainNavigation()).toBeNull();
    expect(screen.queryByText("Page body")).toBeNull();
    expect(screen.queryByText("Acme")).toBeNull();
  });

  it("answers not found for a page the role cannot open", async () => {
    navigation.pathname = "/orgs/acme/settings/members";
    respond(200, me());
    renderShell();
    expect(await screen.findByRole("heading", { name: "Page not found" })).toBeTruthy();
    expect(screen.queryByText("Page body")).toBeNull();
    expect(within(mainNavigation()!).queryByRole("link", { name: "Members" })).toBeNull();
  });

  it("answers not found for the teams page when the role cannot manage teams", async () => {
    navigation.pathname = "/orgs/acme/settings/teams";
    respond(200, me());
    renderShell();
    expect(await screen.findByRole("heading", { name: "Page not found" })).toBeTruthy();
    expect(screen.queryByText("Page body")).toBeNull();
    expect(within(mainNavigation()!).queryByRole("link", { name: "Teams" })).toBeNull();
  });

  it("answers not found for an organization the user does not belong to, without navigation", async () => {
    navigation.pathname = "/orgs/initech";
    respond(200, me());
    renderShell("initech");
    expect(await screen.findByRole("heading", { name: "Page not found" })).toBeTruthy();
    expect(mainNavigation()).toBeNull();
  });

  it("asks before switching to another of the user's organizations", async () => {
    navigation.pathname = "/orgs/globex/events";
    respond(200, me({ memberships: [acme, globex] }));
    renderShell("globex");
    expect(await screen.findByRole("heading", { name: "Open Globex Research?" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Switch to Globex Research" })).toBeTruthy();
    expect(mainNavigation()).toBeNull();
  });

  it("offers the organization switcher only with two or more memberships", async () => {
    respond(200, me({ memberships: [acme, globex] }));
    renderShell();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: /^Acme.*Switch organization$/ }));
    const dialog = await screen.findByRole("dialog", { name: "Switch organization" });
    expect(within(dialog).getByRole("button", { name: /Globex Research/ })).toBeTruthy();
    expect(within(dialog).getByRole("button", { name: /Acme/ }).getAttribute("aria-current")).toBe("true");
  });

  it("has no switcher with a single membership", async () => {
    respond(200, me());
    renderShell();
    await screen.findByRole("navigation", { name: "Main" });
    expect(screen.queryByRole("button", { name: /Switch organization/ })).toBeNull();
  });

  it("sends a signed-out visitor to sign-in with the page to return to", async () => {
    respond(401, { title: "Unauthorized" });
    const replace = vi.fn();
    vi.stubGlobal("location", { ...window.location, pathname: "/orgs/acme/events", search: "?x=1", replace });
    try {
      renderShell();
      await waitFor(() => expect(replace).toHaveBeenCalledWith("/sign-in?returnTo=%2Forgs%2Facme%2Fevents%3Fx%3D1"));
      expect(mainNavigation()).toBeNull();
    } finally {
      vi.unstubAllGlobals();
    }
  });
});

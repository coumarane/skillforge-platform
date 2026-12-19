import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { AnchorHTMLAttributes } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/components/query-provider";
import { StaffSessionContext, type Me } from "@/lib/session";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useParams: () => ({ assessmentId: "a-1" }), useRouter: () => ({ push }) }));
vi.mock("next/link", () => ({
  default: ({ href, children, ...props }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

const { TemplateEditorScreen } = await import("./template-editor-screen");

const acme = { organizationId: "o-acme", slug: "acme", name: "Acme", roles: ["recruiter"] };
const me: Me = {
  userId: "u-recruiter",
  email: "recruiter@acme.test",
  displayName: "Rick Recruiter",
  organizationId: acme.organizationId,
  activeOrganization: acme,
  memberships: [acme],
  candidateId: null,
  permissions: ["assessments.read", "assessments.write", "assessments.schedule", "challenges.read"],
};

afterEach(() => {
  cleanup();
  push.mockReset();
});

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

describe("TemplateEditorScreen", () => {
  it("adds a published item and opens a window", async () => {
    const user = userEvent.setup();
    let items: { id: string; challengeVersionId: string; weight: string; position: number }[] = [];
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = String(input);
      if (path === "/api/v1/assessments/a-1") {
        return json({ id: "a-1", title: "Backend screen", status: "draft", durationSeconds: 1800, items, warnings: [] });
      }
      if (path === "/api/v1/challenges") {
        return json({ data: [{ id: "c-1", title: "Primary key", state: "published", versionId: "v-1" }] });
      }
      if (path === "/api/v1/assessments/a-1/items" && init?.method === "POST") {
        items = [{ id: "i-1", challengeVersionId: "v-1", weight: "1", position: 1 }];
        return json({ id: "a-1", title: "Backend screen", status: "draft", durationSeconds: 1800, items, warnings: [] });
      }
      if (path === "/api/v1/events" && init?.method === "POST") {
        return json({ eventId: "e-9", status: "open" });
      }
      return json({ detail: "not found" }, 404);
    });

    render(
      <QueryProvider>
        <StaffSessionContext.Provider value={{ me, organization: acme, permissions: new Set(me.permissions) }}>
          <TemplateEditorScreen />
        </StaffSessionContext.Provider>
      </QueryProvider>,
    );

    await screen.findByRole("heading", { name: "Backend screen" });
    await user.selectOptions(screen.getByLabelText("Published version"), "v-1");
    await user.click(screen.getByRole("button", { name: "Add published item" }));
    await waitFor(() => expect(screen.getByText(/v-1/)).toBeTruthy());
    await user.click(screen.getByRole("button", { name: "Open a window" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/orgs/acme/events/e-9"));
    expect(fetchMock.mock.calls.some((call) => String(call[0]) === "/api/v1/events" && call[1]?.method === "POST")).toBe(true);
  });
});

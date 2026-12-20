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

const draft = {
  id: "a-1",
  title: "Backend screen",
  status: "draft",
  durationSeconds: 1800,
  passingThresholdPercent: null as string | null,
  randomizeOrder: false,
  toolsPolicy: "",
  documentationPolicy: "",
  version: 1,
  items: [] as { id: string; challengeVersionId: string; weight: string; position: number; mandatory: boolean }[],
  warnings: [] as { code: string }[],
};

describe("TemplateEditorScreen", () => {
  it("adds a published item and opens a window", async () => {
    const user = userEvent.setup();
    let current = { ...draft, items: [...draft.items] };
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = String(input);
      if (path === "/api/v1/assessments/a-1") return json(current);
      if (path === "/api/v1/challenges") {
        return json({ data: [{ id: "c-1", title: "Primary key", state: "published", versionId: "v-1" }] });
      }
      if (path === "/api/v1/assessments/a-1/items" && init?.method === "POST") {
        const body = JSON.parse(String(init.body));
        current = {
          ...current,
          items: [{ id: "i-1", challengeVersionId: "v-1", weight: "1", position: 1, mandatory: body.mandatory }],
        };
        return json(current);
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
    expect(screen.getByText(/weight 1 · Mandatory/)).toBeTruthy();
    const added = fetchMock.mock.calls.find((call) => String(call[0]) === "/api/v1/assessments/a-1/items" && call[1]?.method === "POST");
    expect(JSON.parse(String(added?.[1]?.body))).toEqual({ challengeVersionId: "v-1", weight: 1, mandatory: true });
    await user.click(screen.getByRole("button", { name: "Open a window" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/orgs/acme/events/e-9"));
    const scheduled = fetchMock.mock.calls.find((call) => String(call[0]) === "/api/v1/events" && call[1]?.method === "POST");
    expect(JSON.parse(String(scheduled?.[1]?.body)).mode).toBe("asynchronous");
  });

  it("opens a live window", async () => {
    const user = userEvent.setup();
    let current = {
      ...draft,
      items: [{ id: "i-1", challengeVersionId: "v-1", weight: "1", position: 1, mandatory: true }],
    };
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = String(input);
      if (path === "/api/v1/assessments/a-1") return json(current);
      if (path === "/api/v1/challenges") {
        return json({ data: [{ id: "c-1", title: "Primary key", state: "published", versionId: "v-1" }] });
      }
      if (path === "/api/v1/assessments/a-1/completion") {
        return json({
          submitted: 0,
          expired: 0,
          cancelled: 0,
          inProgress: 0,
          durationSeconds: { count: 0, average: null },
          scoreDistribution: [],
        });
      }
      if (path === "/api/v1/events" && init?.method === "POST") {
        return json({ eventId: "e-live", status: "open", mode: "live" });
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
    await user.selectOptions(screen.getByLabelText("Mode"), "live");
    await user.click(screen.getByRole("button", { name: "Open a window" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/orgs/acme/events/e-live"));
    const scheduled = fetchMock.mock.calls.find((call) => String(call[0]) === "/api/v1/events" && call[1]?.method === "POST");
    expect(JSON.parse(String(scheduled?.[1]?.body)).mode).toBe("live");
  });

  it("adds an optional published item", async () => {
    const user = userEvent.setup();
    let current = { ...draft, items: [...draft.items] };
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = String(input);
      if (path === "/api/v1/assessments/a-1") return json(current);
      if (path === "/api/v1/challenges") {
        return json({ data: [{ id: "c-1", title: "Primary key", state: "published", versionId: "v-1" }] });
      }
      if (path === "/api/v1/assessments/a-1/items" && init?.method === "POST") {
        const body = JSON.parse(String(init.body));
        current = {
          ...current,
          items: [{ id: "i-1", challengeVersionId: "v-1", weight: "1", position: 1, mandatory: body.mandatory }],
        };
        return json(current);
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
    await user.click(screen.getByRole("checkbox", { name: "Mandatory item" }));
    await user.click(screen.getByRole("button", { name: "Add published item" }));
    await waitFor(() => expect(screen.getByText(/Optional/)).toBeTruthy());
    const added = fetchMock.mock.calls.find((call) => String(call[0]) === "/api/v1/assessments/a-1/items" && call[1]?.method === "POST");
    expect(JSON.parse(String(added?.[1]?.body))).toEqual({ challengeVersionId: "v-1", weight: 1, mandatory: false });
  });

  it("saves draft template details with the current version", async () => {
    const user = userEvent.setup();
    let current = { ...draft };
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = String(input);
      if (path === "/api/v1/assessments/a-1" && (!init || init.method === undefined || init.method === "GET")) return json(current);
      if (path === "/api/v1/challenges") return json({ data: [] });
      if (path === "/api/v1/assessments/a-1" && init?.method === "PATCH") {
        const body = JSON.parse(String(init.body));
        current = {
          ...current,
          title: body.title,
          durationSeconds: body.durationSeconds,
          passingThresholdPercent: body.passingThresholdPercent === null ? null : String(body.passingThresholdPercent),
          randomizeOrder: body.randomizeOrder,
          toolsPolicy: body.toolsPolicy,
          documentationPolicy: body.documentationPolicy,
          version: current.version + 1,
        };
        return json(current);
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

    expect(await screen.findByDisplayValue("Backend screen")).toBeTruthy();
    await user.clear(screen.getByLabelText("Title"));
    await user.type(screen.getByLabelText("Title"), "Platform screen");
    await user.clear(screen.getByLabelText("Duration in seconds"));
    await user.type(screen.getByLabelText("Duration in seconds"), "2400");
    await user.type(screen.getByLabelText("Pass threshold percent"), "70");
    await user.click(screen.getByRole("checkbox", { name: "Randomize item order" }));
    await user.type(screen.getByLabelText("Tools policy"), "No external collaboration.");
    await user.type(screen.getByLabelText("Documentation policy"), "Language documentation is allowed.");
    await user.click(screen.getByRole("button", { name: "Save template" }));
    await waitFor(() => {
      const patched = fetchMock.mock.calls.find((call) => String(call[0]) === "/api/v1/assessments/a-1" && call[1]?.method === "PATCH");
      expect(JSON.parse(String(patched?.[1]?.body))).toEqual({
        version: 1,
        title: "Platform screen",
        durationSeconds: 2400,
        passingThresholdPercent: 70,
        randomizeOrder: true,
        toolsPolicy: "No external collaboration.",
        documentationPolicy: "Language documentation is allowed.",
      });
    });
    expect(await screen.findByRole("heading", { name: "Platform screen" })).toBeTruthy();
  });

  it("hides edit controls without assessments.write", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const path = String(input);
      if (path === "/api/v1/assessments/a-1") {
        return json({
          ...draft,
          items: [{ id: "i-1", challengeVersionId: "v-1", weight: "1", position: 1, mandatory: true }],
        });
      }
      return json({ detail: "not found" }, 404);
    });
    const author = {
      ...me,
      userId: "u-author",
      email: "author@acme.test",
      displayName: "Ann Author",
      permissions: ["assessments.read", "challenges.read"],
      activeOrganization: { ...acme, roles: ["challenge_author"] },
    };
    render(
      <QueryProvider>
        <StaffSessionContext.Provider value={{ me: author, organization: acme, permissions: new Set(author.permissions) }}>
          <TemplateEditorScreen />
        </StaffSessionContext.Provider>
      </QueryProvider>,
    );
    expect(await screen.findByRole("heading", { name: "Backend screen" })).toBeTruthy();
    expect(screen.getByText("1800")).toBeTruthy();
    expect(screen.getByText("Not set")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Save template" })).toBeNull();
    expect(screen.queryByLabelText("Title")).toBeNull();
    expect(screen.queryByRole("button", { name: "Add published item" })).toBeNull();
    expect(screen.queryByLabelText("Mandatory item")).toBeNull();
    expect(screen.queryByRole("button", { name: "Open a window" })).toBeNull();
    expect(screen.queryByLabelText("Mode")).toBeNull();
  });

  it("shows completion counts without a ranking", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const path = String(input);
      if (path === "/api/v1/assessments/a-1") {
        return json({ ...draft, status: "published" });
      }
      if (path === "/api/v1/assessments/a-1/completion") {
        return json({
          assessmentId: "a-1",
          submitted: 3,
          expired: 1,
          cancelled: 2,
          inProgress: 0,
          durationSeconds: { count: 3, average: 120 },
          scoreDistribution: [{ scoreTotal: 4, count: 2 }],
        });
      }
      return json({ detail: "not found" }, 404);
    });
    const monitor = { ...me, permissions: [...me.permissions, "assessments.monitor"] };
    render(
      <QueryProvider>
        <StaffSessionContext.Provider value={{ me: monitor, organization: acme, permissions: new Set(monitor.permissions) }}>
          <TemplateEditorScreen />
        </StaffSessionContext.Provider>
      </QueryProvider>,
    );
    expect(await screen.findByText("Completion")).toBeTruthy();
    expect(screen.getByText("3")).toBeTruthy();
    expect(screen.getByText("1")).toBeTruthy();
    expect(screen.getByText("2")).toBeTruthy();
    expect(screen.getByText("4: 2")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /shortlist/i })).toBeNull();
    expect(screen.queryByText(/hire/i)).toBeNull();
    expect(screen.queryByRole("button", { name: "Save template" })).toBeNull();
  });
});

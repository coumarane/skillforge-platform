import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/components/query-provider";

vi.mock("next/navigation", () => ({ useParams: () => ({ attemptId: "att-1" }) }));

const { ExamShell } = await import("./exam-shell");

afterEach(() => {
  cleanup();
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

const attempt = {
  id: "att-1",
  state: "in_progress",
  serverNow: "2026-12-19T12:00:00Z",
  serverDeadlineAt: "2026-12-19T13:00:00Z",
  policy: { tools: "No collaboration.", documentation: "Language docs allowed." },
  items: [
    {
      id: "item-1",
      position: 1,
      title: "Primary key",
      type: "single_choice",
      instructionsMarkdown: "Choose one.",
      draft: { optionId: "a" },
      draftVersion: 2,
      publicConfig: { options: [{ id: "a", markdown: "id" }, { id: "b", markdown: "name" }] },
      assets: [{ id: "a-public", kind: "starter", visibility: "public", mediaType: "text/plain", byteSize: 12 }],
    },
    {
      id: "item-2",
      position: 2,
      title: "Foreign key",
      type: "single_choice",
      instructionsMarkdown: "Choose one.",
      draft: { optionId: "b" },
      draftVersion: 1,
      publicConfig: { options: [{ id: "a", markdown: "user_id" }, { id: "b", markdown: "title" }] },
    },
  ],
};

describe("ExamShell", () => {
  it("restores drafts and the server deadline after reload", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      if (String(input) === "/api/v1/attempts/att-1") return json(attempt);
      return json({ detail: "not found" }, 404);
    });
    render(
      <QueryProvider>
        <ExamShell />
      </QueryProvider>,
    );
    expect(await screen.findByRole("heading", { name: "Primary key" })).toBeTruthy();
    expect(screen.getByRole("radio", { name: "id" })).toHaveProperty("checked", true);
    expect(screen.getByText(/Ends/)).toBeTruthy();
    expect(document.body.textContent).not.toContain("correctOptionIds");
    expect(screen.getByRole("button", { name: "Download starter" })).toBeTruthy();
  });

  it("downloads a public asset and keeps confidential files off the page", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const path = String(input);
      if (path === "/api/v1/attempts/att-1") return json(attempt);
      if (path === "/api/v1/assets/a-public") {
        return new Response("starter notes", { status: 200, headers: { "content-type": "text/plain" } });
      }
      return json({ detail: "not found" }, 404);
    });
    const createObjectURL = vi.fn(() => "blob:asset");
    const revokeObjectURL = vi.fn();
    Object.defineProperty(URL, "createObjectURL", { configurable: true, writable: true, value: createObjectURL });
    Object.defineProperty(URL, "revokeObjectURL", { configurable: true, writable: true, value: revokeObjectURL });
    render(
      <QueryProvider>
        <ExamShell />
      </QueryProvider>,
    );
    await screen.findByRole("heading", { name: "Primary key" });
    expect(screen.queryByText("solution")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Download starter" }));
    await waitFor(() => {
      expect(fetchMock.mock.calls.some((call) => String(call[0]) === "/api/v1/assets/a-public")).toBe(true);
    });
    expect(createObjectURL).toHaveBeenCalled();
  });

  it("requires confirmation before submit", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = String(input);
      if (path === "/api/v1/attempts/att-1") return json(attempt);
      if (path === "/api/v1/attempts/att-1:submit" && init?.method === "POST") return json({ state: "submitted" });
      return json({ detail: "not found" }, 404);
    });
    render(
      <QueryProvider>
        <ExamShell />
      </QueryProvider>,
    );
    await screen.findByRole("heading", { name: "Primary key" });
    await user.click(screen.getByRole("button", { name: "Submit answers" }));
    expect(fetchMock.mock.calls.some((call) => String(call[0]).endsWith(":submit"))).toBe(false);
    await user.click(screen.getByRole("button", { name: /^Submit$/ }));
    await waitFor(() => expect(screen.getByText("Your answers were submitted")).toBeTruthy());
  });

  it("renders sanitized Markdown instructions and options", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      if (String(input) === "/api/v1/attempts/att-1") {
        return json({
          ...attempt,
          items: [
            {
              ...attempt.items[0],
              instructionsMarkdown: "## Read first\n\n- Check **nulls**\n\n<script>alert(1)</script>",
              publicConfig: { options: [{ id: "a", markdown: "Use `IS NULL`" }, { id: "b", markdown: "name" }] },
            },
          ],
        });
      }
      return json({ detail: "not found" }, 404);
    });
    const { container } = render(
      <QueryProvider>
        <ExamShell />
      </QueryProvider>,
    );
    expect(await screen.findByRole("heading", { level: 2, name: "Read first" })).toBeTruthy();
    expect(screen.getByText("nulls")).toBeTruthy();
    expect(screen.getByRole("radio", { name: "Use IS NULL" })).toBeTruthy();
    expect(container.querySelector("script")).toBeNull();
    expect(document.body.textContent).not.toContain("correctOptionIds");
  });

  it("exports only the signed-in candidate from the examination shell", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = String(input);
      if (path === "/api/v1/attempts/att-1") return json(attempt);
      if (path === "/api/v1/me") {
        return json({
          userId: "u-candidate",
          email: null,
          displayName: "Casey",
          organizationId: "o-acme",
          activeOrganization: null,
          memberships: [],
          candidateId: "cand-1",
          permissions: ["attempts.take", "reports.read", "candidates.export"],
        });
      }
      if (path === "/api/v1/candidates/cand-1:export" && init?.method === "POST") {
        return json({
          candidate: { id: "cand-1", email: "casey@example.test", displayName: "Casey", status: "active" },
          assignments: [],
          submissions: [],
          publishedScores: [],
        });
      }
      return json({ detail: "not found" }, 404);
    });
    const createObjectURL = vi.fn(() => "blob:export");
    const revokeObjectURL = vi.fn();
    Object.defineProperty(URL, "createObjectURL", { configurable: true, writable: true, value: createObjectURL });
    Object.defineProperty(URL, "revokeObjectURL", { configurable: true, writable: true, value: revokeObjectURL });
    render(
      <QueryProvider>
        <ExamShell />
      </QueryProvider>,
    );
    expect(await screen.findByRole("button", { name: "Export my data" })).toBeTruthy();
    await user.click(screen.getByRole("button", { name: "Export my data" }));
    await waitFor(() => {
      expect(fetchMock.mock.calls.some((call) => String(call[0]) === "/api/v1/candidates/cand-1:export")).toBe(true);
    });
    expect(fetchMock.mock.calls.some((call) => String(call[0]).includes("cand-2"))).toBe(false);
    expect(createObjectURL).toHaveBeenCalled();
    expect(document.body.textContent).not.toContain("correctOptionIds");
  });

  it("does not offer submit after the server deadline", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      json({ ...attempt, state: "expired", serverDeadlineAt: "2026-12-19T11:00:00Z" }),
    );
    render(
      <QueryProvider>
        <ExamShell />
      </QueryProvider>,
    );
    expect(await screen.findByText("This attempt has expired")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Submit answers" })).toBeNull();
  });
});

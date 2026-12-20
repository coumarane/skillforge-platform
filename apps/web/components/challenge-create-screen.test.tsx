import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { AnchorHTMLAttributes } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/components/query-provider";
import { StaffSessionContext, type Me } from "@/lib/session";

const push = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
vi.mock("next/link", () => ({
  default: ({ href, children, ...props }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

const { ChallengeCreateScreen } = await import("./challenge-create-screen");

const acme = { organizationId: "o-acme", slug: "acme", name: "Acme", roles: ["challenge_author"] };

const me: Me = {
  userId: "u-author",
  email: "author@acme.test",
  displayName: "Ann Author",
  organizationId: acme.organizationId,
  activeOrganization: acme,
  memberships: [acme],
  candidateId: null,
  permissions: ["challenges.read", "challenges.write", "challenges.publish"],
};

afterEach(() => {
  cleanup();
  push.mockReset();
});

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

describe("ChallengeCreateScreen", () => {
  it("drafts a single-choice item", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = String(input);
      if (path === "/api/v1/challenge-categories" && init?.method !== "POST") return json({ data: [] });
      if (path === "/api/v1/challenges" && init?.method === "POST") return json({ challengeId: "c-9", versionId: "v-9", state: "draft" });
      return json({ detail: "not found" }, 404);
    });
    render(
      <QueryProvider>
        <StaffSessionContext.Provider value={{ me, organization: acme, permissions: new Set(me.permissions) }}>
          <ChallengeCreateScreen />
        </StaffSessionContext.Provider>
      </QueryProvider>,
    );
    await user.type(screen.getByLabelText("Slug"), "primary-key");
    await user.type(screen.getByLabelText("Title"), "Primary key");
    await user.type(screen.getByLabelText("Instructions"), "Choose one.");
    await user.type(screen.getByLabelText("Option A"), "A column");
    await user.type(screen.getByLabelText("Option B"), "A table");
    await user.click(screen.getByRole("button", { name: "Save draft" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/orgs/acme/challenges/c-9"));
    const posted = fetchMock.mock.calls.find((call) => call[1]?.method === "POST");
    expect(JSON.parse(String(posted?.[1]?.body))).toMatchObject({
      slug: "primary-key",
      type: "single_choice",
      correctOptionIds: ["a"],
      difficulty: "intermediate",
      estimatedDurationSeconds: 600,
    });
  });

  it("posts difficulty, duration, skills, tags and category", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = String(input);
      if (path === "/api/v1/challenge-categories" && init?.method !== "POST") {
        return json({ data: [{ id: "cat-1", name: "Databases" }] });
      }
      if (path === "/api/v1/challenges" && init?.method === "POST") return json({ challengeId: "c-9", versionId: "v-9", state: "draft" });
      return json({ detail: "not found" }, 404);
    });
    render(
      <QueryProvider>
        <StaffSessionContext.Provider value={{ me, organization: acme, permissions: new Set(me.permissions) }}>
          <ChallengeCreateScreen />
        </StaffSessionContext.Provider>
      </QueryProvider>,
    );
    expect(await screen.findByRole("option", { name: "Databases" })).toBeTruthy();
    await user.type(screen.getByLabelText("Slug"), "primary-key");
    await user.type(screen.getByLabelText("Title"), "Primary key");
    await user.type(screen.getByLabelText("Instructions"), "Choose one.");
    await user.type(screen.getByLabelText("Option A"), "A column");
    await user.type(screen.getByLabelText("Option B"), "A table");
    await user.selectOptions(screen.getByLabelText("Difficulty"), "advanced");
    await user.clear(screen.getByLabelText("Estimated duration (seconds)"));
    await user.type(screen.getByLabelText("Estimated duration (seconds)"), "900");
    await user.type(screen.getByLabelText("Skills"), "sql, indexing");
    await user.type(screen.getByLabelText("Tags"), "backend");
    await user.selectOptions(screen.getByLabelText("Category"), "cat-1");
    await user.click(screen.getByRole("button", { name: "Save draft" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/orgs/acme/challenges/c-9"));
    const posted = fetchMock.mock.calls.find((call) => String(call[0]) === "/api/v1/challenges" && call[1]?.method === "POST");
    expect(JSON.parse(String(posted?.[1]?.body))).toMatchObject({
      difficulty: "advanced",
      estimatedDurationSeconds: 900,
      skills: ["sql", "indexing"],
      tags: ["backend"],
      categoryId: "cat-1",
    });
  });

  it("creates a category from the draft form", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = String(input);
      if (path === "/api/v1/challenge-categories" && init?.method === "POST") return json({ id: "cat-2", name: "Security" });
      if (path === "/api/v1/challenge-categories") return json({ data: [] });
      return json({ detail: "not found" }, 404);
    });
    render(
      <QueryProvider>
        <StaffSessionContext.Provider value={{ me, organization: acme, permissions: new Set(me.permissions) }}>
          <ChallengeCreateScreen />
        </StaffSessionContext.Provider>
      </QueryProvider>,
    );
    await user.type(await screen.findByLabelText("Category name"), "Security");
    await user.click(screen.getByRole("button", { name: "Create category" }));
    await waitFor(() => {
      const posted = fetchMock.mock.calls.find((call) => String(call[0]) === "/api/v1/challenge-categories" && call[1]?.method === "POST");
      expect(JSON.parse(String(posted?.[1]?.body))).toEqual({ name: "Security" });
    });
  });

  it("posts named rubric criteria and confidential notes", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = String(input);
      if (path === "/api/v1/challenge-categories" && init?.method !== "POST") return json({ data: [] });
      if (path === "/api/v1/challenges" && init?.method === "POST") return json({ challengeId: "c-9", versionId: "v-9", state: "draft" });
      return json({ detail: "not found" }, 404);
    });
    render(
      <QueryProvider>
        <StaffSessionContext.Provider value={{ me, organization: acme, permissions: new Set(me.permissions) }}>
          <ChallengeCreateScreen />
        </StaffSessionContext.Provider>
      </QueryProvider>,
    );
    await user.type(screen.getByLabelText("Slug"), "incident-write-up");
    await user.type(screen.getByLabelText("Title"), "Incident write-up");
    await user.type(screen.getByLabelText("Instructions"), "Describe the failure.");
    await user.selectOptions(screen.getByLabelText("Type"), "scenario");
    await user.clear(screen.getByLabelText("Criterion key 1"));
    await user.type(screen.getByLabelText("Criterion key 1"), "clarity");
    await user.clear(screen.getByLabelText("Criterion name 1"));
    await user.type(screen.getByLabelText("Criterion name 1"), "Clarity");
    await user.clear(screen.getByLabelText("Weight 1"));
    await user.type(screen.getByLabelText("Weight 1"), "2");
    await user.clear(screen.getByLabelText("Maximum score 1"));
    await user.type(screen.getByLabelText("Maximum score 1"), "5");
    await user.type(screen.getByLabelText("Confidential notes 1"), "Look for structure.");
    await user.click(screen.getByRole("button", { name: "Add criterion" }));
    await user.clear(screen.getByLabelText("Criterion key 2"));
    await user.type(screen.getByLabelText("Criterion key 2"), "depth");
    await user.type(screen.getByLabelText("Criterion name 2"), "Depth");
    await user.clear(screen.getByLabelText("Weight 2"));
    await user.type(screen.getByLabelText("Weight 2"), "3");
    await user.clear(screen.getByLabelText("Maximum score 2"));
    await user.type(screen.getByLabelText("Maximum score 2"), "5");
    await user.type(screen.getByLabelText("Author notes"), "Score the reasoning.");
    await user.click(screen.getByRole("button", { name: "Save draft" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/orgs/acme/challenges/c-9"));
    const posted = fetchMock.mock.calls.find((call) => String(call[0]) === "/api/v1/challenges" && call[1]?.method === "POST");
    expect(JSON.parse(String(posted?.[1]?.body))).toMatchObject({
      type: "scenario",
      authorNotes: "Score the reasoning.",
      criteria: [
        { key: "clarity", name: "Clarity", weight: 2, maxScore: 5, notes: "Look for structure." },
        { key: "depth", name: "Depth", weight: 3, maxScore: 5, notes: "" },
      ],
    });
  });

  it("posts proportional scoring and an extra-selection penalty", async () => {
    const user = userEvent.setup();
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = String(input);
      if (path === "/api/v1/challenge-categories" && init?.method !== "POST") return json({ data: [] });
      if (path === "/api/v1/challenges" && init?.method === "POST") return json({ challengeId: "c-9", versionId: "v-9", state: "draft" });
      return json({ detail: "not found" }, 404);
    });
    render(
      <QueryProvider>
        <StaffSessionContext.Provider value={{ me, organization: acme, permissions: new Set(me.permissions) }}>
          <ChallengeCreateScreen />
        </StaffSessionContext.Provider>
      </QueryProvider>,
    );
    await user.type(screen.getByLabelText("Slug"), "indexes");
    await user.type(screen.getByLabelText("Title"), "Indexes");
    await user.type(screen.getByLabelText("Instructions"), "Choose both.");
    await user.selectOptions(screen.getByLabelText("Type"), "multiple_choice");
    await user.type(screen.getByLabelText("Option A"), "B-tree");
    await user.type(screen.getByLabelText("Option B"), "Hash");
    await user.clear(screen.getByLabelText("Correct option"));
    await user.type(screen.getByLabelText("Correct option"), "a,b");
    await user.selectOptions(screen.getByLabelText("Scoring"), "proportional");
    await user.click(screen.getByLabelText("Penalize extra selections"));
    await user.click(screen.getByRole("button", { name: "Save draft" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/orgs/acme/challenges/c-9"));
    const posted = fetchMock.mock.calls.find((call) => String(call[0]) === "/api/v1/challenges" && call[1]?.method === "POST");
    expect(JSON.parse(String(posted?.[1]?.body))).toMatchObject({
      type: "multiple_choice",
      scoring: "proportional",
      penalizeExtra: true,
      correctOptionIds: ["a", "b"],
    });
  });
});

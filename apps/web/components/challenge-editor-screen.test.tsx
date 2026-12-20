import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { AnchorHTMLAttributes } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/components/query-provider";
import { StaffSessionContext, type Me } from "@/lib/session";

const push = vi.fn();

vi.mock("next/navigation", () => ({ useParams: () => ({ challengeId: "c-1" }), useRouter: () => ({ push }) }));
vi.mock("next/link", () => ({
  default: ({ href, children, ...props }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

const { ChallengeEditorScreen } = await import("./challenge-editor-screen");

const acme = { organizationId: "o-acme", slug: "acme", name: "Acme", roles: ["challenge_author"] };

const me: Me = {
  userId: "u-author",
  email: "author@acme.test",
  displayName: "Ann Author",
  organizationId: acme.organizationId,
  activeOrganization: acme,
  memberships: [acme],
  candidateId: null,
  permissions: ["challenges.read", "challenges.write", "challenges.publish", "challenges.solutions.read"],
};

afterEach(() => {
  cleanup();
  push.mockReset();
});

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

const draftVersion = {
  id: "v-1",
  challengeId: "c-1",
  state: "draft",
  type: "single_choice",
  title: "Primary key",
  instructionsMarkdown: "Choose one.",
  publicConfig: { options: [{ id: "a", markdown: "A column" }, { id: "b", markdown: "A table" }] },
  configuration: { correctOptionIds: ["a"] },
  prerequisites: [] as string[],
  difficulty: "intermediate",
  estimatedDurationSeconds: 600,
  skills: ["sql"],
  tags: ["backend"],
  categoryId: "cat-1",
  categoryName: "Databases",
  assets: [] as { id: string; kind: string; visibility: string; mediaType: string; byteSize: number }[],
  version: 1,
};

const publishedVersion = { ...draftVersion, state: "published" };

function mockChallenge(state: "draft" | "published", extra?: (path: string, init?: RequestInit) => Response | null) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
    const path = String(input);
    const handled = extra?.(path, init);
    if (handled) return handled;
    if (path === "/api/v1/challenges") {
      return json({
        data: [
          { id: "c-1", slug: "primary-key", title: "Primary key", type: "single_choice", state, versionId: "v-1", versionNumber: 1 },
          { id: "c-2", slug: "foundations", title: "Foundations", type: "single_choice", state: "published", versionId: "v-foundations", versionNumber: 1 },
        ],
        page: { nextCursor: null, limit: 50 },
      });
    }
    if (path === "/api/v1/challenges/c-1") {
      return json({
        id: "c-1",
        slug: "primary-key",
        versions: [{ id: "v-1", versionNumber: 1, state, type: "single_choice", title: "Primary key" }],
      });
    }
    if (path === "/api/v1/challenges/c-2") {
      return json({
        id: "c-2",
        slug: "foundations",
        versions: [{ id: "v-foundations", versionNumber: 1, state: "published", type: "single_choice", title: "Foundations" }],
      });
    }
    if (path === "/api/v1/challenge-categories") {
      return json({ data: [{ id: "cat-1", name: "Databases" }] });
    }
    if (path === "/api/v1/challenge-versions/v-1") {
      return json(state === "draft" ? draftVersion : publishedVersion);
    }
    if (path === "/api/v1/challenge-versions/v-1:preview") {
      return json({
        id: "v-1",
        type: "single_choice",
        title: "Primary key",
        instructionsMarkdown: "Choose one.",
        publicConfig: { options: [{ id: "a", markdown: "A column" }, { id: "b", markdown: "A table" }] },
        assets: [{ id: "a-public", kind: "starter", visibility: "public", mediaType: "text/plain", byteSize: 12 }],
      });
    }
    return json({ detail: "not found" }, 404);
  });
}

function renderEditor() {
  render(
    <QueryProvider>
      <StaffSessionContext.Provider value={{ me, organization: acme, permissions: new Set(me.permissions) }}>
        <ChallengeEditorScreen />
      </StaffSessionContext.Provider>
    </QueryProvider>,
  );
}

describe("ChallengeEditorScreen", () => {
  it("keeps the answer key out of the candidate preview", async () => {
    mockChallenge("draft");
    renderEditor();

    const preview = await screen.findByRole("region", { name: "Candidate preview" });
    expect(within(preview).getByText("A column")).toBeTruthy();
    expect(within(preview).getByText("Choose one.")).toBeTruthy();
    expect(within(preview).queryByText("correctOptionIds")).toBeNull();
    expect(within(preview).queryByText("Answer key")).toBeNull();
    expect(screen.getByText("Answer key")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Publish" })).toBeTruthy();
    expect(screen.getByRole("button", { name: "Submit for review" })).toBeTruthy();
    expect(screen.queryByRole("button", { name: "New version" })).toBeNull();
    expect(await screen.findByRole("button", { name: "Save prerequisites" })).toBeTruthy();
  });

  it("renders sanitized Markdown in the candidate preview", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const path = String(input);
      if (path === "/api/v1/challenges/c-1") {
        return json({
          id: "c-1",
          slug: "primary-key",
          categoryId: null,
          versions: [
            {
              id: "v-1",
              versionNumber: 1,
              state: "draft",
              type: "single_choice",
              title: "Primary key",
              instructionsMarkdown: "## Read first\n\n- Check **nulls**",
              difficulty: "intermediate",
              estimatedDurationSeconds: 600,
              skills: [],
              tags: [],
              prerequisites: [],
            },
          ],
        });
      }
      if (path === "/api/v1/challenge-versions/v-1") {
        return json({
          ...draftVersion,
          instructionsMarkdown: "## Read first\n\n- Check **nulls**",
        });
      }
      if (path === "/api/v1/challenge-versions/v-1:preview") {
        return json({
          id: "v-1",
          type: "single_choice",
          title: "Primary key",
          instructionsMarkdown: "## Read first\n\n- Check **nulls**\n\n<script>alert(1)</script>",
          publicConfig: { options: [{ id: "a", markdown: "Use `IS NULL`" }, { id: "b", markdown: "A table" }] },
          assets: [],
        });
      }
      if (path.startsWith("/api/v1/challenges?")) return json({ data: [] });
      if (path === "/api/v1/challenge-categories") return json({ data: [] });
      return json({ detail: "not found" }, 404);
    });
    renderEditor();
    const preview = await screen.findByRole("region", { name: "Candidate preview" });
    expect(await within(preview).findByRole("heading", { level: 2, name: "Read first" })).toBeTruthy();
    expect(within(preview).getByText("nulls")).toBeTruthy();
    expect(within(preview).getByText("IS NULL")).toBeTruthy();
    expect(preview.querySelector("script")).toBeNull();
    expect(within(preview).queryByText("correctOptionIds")).toBeNull();
  });

  it("submits a draft for review", async () => {
    const fetchMock = mockChallenge("draft", (path, init) => {
      if (path === "/api/v1/challenge-versions/v-1:submit-review" && init?.method === "POST") {
        return json({ versionId: "v-1", state: "in_review" });
      }
      return null;
    });
    renderEditor();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Submit for review" }));
    await waitFor(() => {
      expect(fetchMock.mock.calls.some((call) => String(call[0]) === "/api/v1/challenge-versions/v-1:submit-review")).toBe(true);
    });
  });

  it("archives a published version and keeps preview free of the answer key", async () => {
    const fetchMock = mockChallenge("published", (path, init) => {
      if (path === "/api/v1/challenge-versions/v-1:archive" && init?.method === "POST") {
        return json({ versionId: "v-1", state: "archived" });
      }
      return null;
    });
    renderEditor();
    const preview = await screen.findByRole("region", { name: "Candidate preview" });
    expect(within(preview).queryByText("correctOptionIds")).toBeNull();
    expect(screen.queryByRole("button", { name: "Publish" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Save prerequisites" })).toBeNull();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Archive" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Archive" }));
    await waitFor(() => {
      expect(fetchMock.mock.calls.some((call) => String(call[0]) === "/api/v1/challenge-versions/v-1:archive")).toBe(true);
    });
  });

  it("duplicates a published challenge into a new draft", async () => {
    const fetchMock = mockChallenge("published", (path, init) => {
      if (path === "/api/v1/challenges/c-1:duplicate" && init?.method === "POST") {
        return json({ challengeId: "c-2", versionId: "v-2", state: "draft" });
      }
      return null;
    });
    renderEditor();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Duplicate" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "Duplicate" }));
    await waitFor(() => {
      expect(fetchMock.mock.calls.some((call) => String(call[0]) === "/api/v1/challenges/c-1:duplicate")).toBe(true);
      expect(push).toHaveBeenCalledWith("/orgs/acme/challenges/c-2");
    });
  });

  it("drafts a new version of a published challenge", async () => {
    const fetchMock = mockChallenge("published", (path, init) => {
      if (path === "/api/v1/challenges/c-1/versions" && init?.method === "POST") {
        return json({ challengeId: "c-1", versionId: "v-2", state: "draft" });
      }
      return null;
    });
    renderEditor();
    const preview = await screen.findByRole("region", { name: "Candidate preview" });
    expect(within(preview).queryByText("correctOptionIds")).toBeNull();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "New version" }));
    await user.click(within(await screen.findByRole("dialog")).getByRole("button", { name: "New version" }));
    await waitFor(() => {
      expect(fetchMock.mock.calls.some((call) => String(call[0]) === "/api/v1/challenges/c-1/versions")).toBe(true);
    });
  });

  it("saves prerequisites on a draft and keeps preview free of the answer key", async () => {
    const fetchMock = mockChallenge("draft", (path, init) => {
      if (path === "/api/v1/challenge-versions/v-1/prerequisites" && init?.method === "PUT") {
        return json({ ...draftVersion, prerequisites: ["v-foundations"] });
      }
      return null;
    });
    renderEditor();
    const preview = await screen.findByRole("region", { name: "Candidate preview" });
    expect(within(preview).queryByText("correctOptionIds")).toBeNull();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("checkbox", { name: "Foundations" }));
    await user.click(screen.getByRole("button", { name: "Save prerequisites" }));
    await waitFor(() => {
      const put = fetchMock.mock.calls.find((call) => String(call[0]) === "/api/v1/challenge-versions/v-1/prerequisites");
      expect(put?.[1]?.method).toBe("PUT");
      expect(JSON.parse(String(put?.[1]?.body))).toEqual({ prerequisiteVersionIds: ["v-foundations"] });
    });
  });

  it("saves metadata on a draft and keeps preview free of the answer key", async () => {
    const fetchMock = mockChallenge("draft", (path, init) => {
      if (path === "/api/v1/challenge-versions/v-1" && init?.method === "PATCH") {
        return json({ ...draftVersion, difficulty: "advanced", estimatedDurationSeconds: 900, skills: ["sql"], tags: ["backend"] });
      }
      return null;
    });
    renderEditor();
    const preview = await screen.findByRole("region", { name: "Candidate preview" });
    expect(within(preview).queryByText("correctOptionIds")).toBeNull();
    const user = userEvent.setup();
    await user.selectOptions(await screen.findByLabelText("Difficulty"), "advanced");
    await user.clear(screen.getByLabelText("Estimated duration (seconds)"));
    await user.type(screen.getByLabelText("Estimated duration (seconds)"), "900");
    await user.click(screen.getByRole("button", { name: "Save draft" }));
    await waitFor(() => {
      const patched = fetchMock.mock.calls.find((call) => String(call[0]) === "/api/v1/challenge-versions/v-1" && call[1]?.method === "PATCH");
      expect(JSON.parse(String(patched?.[1]?.body))).toMatchObject({
        difficulty: "advanced",
        estimatedDurationSeconds: 900,
        skills: ["sql"],
        tags: ["backend"],
      });
    });
  });

  it("creates a category from the editor and hides metadata edits after publish", async () => {
    const fetchMock = mockChallenge("published", (path, init) => {
      if (path === "/api/v1/challenge-categories" && init?.method === "POST") return json({ id: "cat-2", name: "Security" });
      return null;
    });
    renderEditor();
    expect((await screen.findAllByText("Databases")).length).toBeGreaterThan(0);
    expect(screen.queryByRole("button", { name: "Save draft" })).toBeNull();
    expect(screen.queryByLabelText("Difficulty")).toBeNull();
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Category name"), "Security");
    await user.click(screen.getByRole("button", { name: "Create category" }));
    await waitFor(() => {
      const posted = fetchMock.mock.calls.find((call) => String(call[0]) === "/api/v1/challenge-categories" && call[1]?.method === "POST");
      expect(JSON.parse(String(posted?.[1]?.body))).toEqual({ name: "Security" });
    });
  });

  it("uploads a public asset and keeps confidential files out of the preview", async () => {
    const fetchMock = mockChallenge("draft", (path, init) => {
      if (path === "/api/v1/challenge-versions/v-1/assets" && init?.method === "POST") {
        return json({ id: "a-public", kind: "starter", visibility: "public", mediaType: "text/plain", byteSize: 12 });
      }
      return null;
    });
    renderEditor();
    const preview = await screen.findByRole("region", { name: "Candidate preview" });
    expect(within(preview).getByText("starter · text/plain")).toBeTruthy();
    expect(within(preview).queryByText("solution · confidential · text/plain")).toBeNull();
    expect(within(preview).queryByText("correctOptionIds")).toBeNull();
    const user = userEvent.setup();
    const file = new File(["starter notes"], "notes.txt", { type: "text/plain" });
    await user.upload(screen.getByLabelText("File"), file);
    await user.click(screen.getByRole("button", { name: "Upload asset" }));
    await waitFor(() => {
      expect(fetchMock.mock.calls.some((call) => String(call[0]) === "/api/v1/challenge-versions/v-1/assets" && call[1]?.method === "POST")).toBe(
        true,
      );
    });
  });

  it("hides asset upload after publish", async () => {
    mockChallenge("published");
    renderEditor();
    expect(await screen.findByText("A published or archived version cannot receive new assets.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Upload asset" })).toBeNull();
  });

  it("saves named rubric criteria and keeps notes out of the candidate preview", async () => {
    const scenarioVersion = {
      ...draftVersion,
      type: "scenario",
      title: "Incident write-up",
      instructionsMarkdown: "Describe the failure.",
      publicConfig: {},
      configuration: { authorNotes: "Score the reasoning." },
      criteria: [
        { key: "clarity", name: "Clarity", weight: 2, maxScore: 5, notes: "Look for structure." },
        { key: "depth", name: "Depth", weight: 3, maxScore: 5, notes: "Look for trade-offs." },
      ],
    };
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = String(input);
      if (path === "/api/v1/challenges") {
        return json({ data: [{ id: "c-1", slug: "incident", title: "Incident write-up", type: "scenario", state: "draft", versionId: "v-1", versionNumber: 1 }] });
      }
      if (path === "/api/v1/challenges/c-1") {
        return json({ id: "c-1", slug: "incident", versions: [{ id: "v-1", versionNumber: 1, state: "draft", type: "scenario", title: "Incident write-up" }] });
      }
      if (path === "/api/v1/challenge-categories") return json({ data: [] });
      if (path === "/api/v1/challenge-versions/v-1" && init?.method === "PATCH") return json({ ...scenarioVersion, version: 2 });
      if (path === "/api/v1/challenge-versions/v-1") return json(scenarioVersion);
      if (path === "/api/v1/challenge-versions/v-1:preview") {
        return json({ id: "v-1", type: "scenario", title: "Incident write-up", instructionsMarkdown: "Describe the failure.", publicConfig: {}, assets: [] });
      }
      return json({ detail: "not found" }, 404);
    });
    renderEditor();
    const preview = await screen.findByRole("region", { name: "Candidate preview" });
    expect(within(preview).queryByText("Look for structure.")).toBeNull();
    expect(within(preview).queryByText("Score the reasoning.")).toBeNull();
    expect(await screen.findByDisplayValue("Clarity")).toBeTruthy();
    const user = userEvent.setup();
    await user.clear(screen.getByLabelText("Weight 1"));
    await user.type(screen.getByLabelText("Weight 1"), "4");
    await user.click(screen.getByRole("button", { name: "Save draft" }));
    await waitFor(() => {
      const patched = fetchMock.mock.calls.find((call) => String(call[0]) === "/api/v1/challenge-versions/v-1" && call[1]?.method === "PATCH");
      expect(JSON.parse(String(patched?.[1]?.body))).toMatchObject({
        authorNotes: "Score the reasoning.",
        criteria: [
          { key: "clarity", name: "Clarity", weight: 4, maxScore: 5, notes: "Look for structure." },
          { key: "depth", name: "Depth", weight: 3, maxScore: 5, notes: "Look for trade-offs." },
        ],
      });
    });
  });

  it("saves proportional scoring and keeps the answer key out of the candidate preview", async () => {
    const multiVersion = {
      ...draftVersion,
      type: "multiple_choice",
      title: "Indexes",
      instructionsMarkdown: "Choose both.",
      publicConfig: { options: [{ id: "a", markdown: "B-tree" }, { id: "b", markdown: "Hash" }, { id: "c", markdown: "Heap" }] },
      configuration: { correctOptionIds: ["a", "b"], scoring: "all_or_nothing", penalizeExtra: false },
    };
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const path = String(input);
      if (path === "/api/v1/challenges") {
        return json({ data: [{ id: "c-1", slug: "indexes", title: "Indexes", type: "multiple_choice", state: "draft", versionId: "v-1", versionNumber: 1 }] });
      }
      if (path === "/api/v1/challenges/c-1") {
        return json({ id: "c-1", slug: "indexes", versions: [{ id: "v-1", versionNumber: 1, state: "draft", type: "multiple_choice", title: "Indexes" }] });
      }
      if (path === "/api/v1/challenge-categories") return json({ data: [] });
      if (path === "/api/v1/challenge-versions/v-1" && init?.method === "PATCH") return json({ ...multiVersion, version: 2 });
      if (path === "/api/v1/challenge-versions/v-1") return json(multiVersion);
      if (path === "/api/v1/challenge-versions/v-1:preview") {
        return json({
          id: "v-1",
          type: "multiple_choice",
          title: "Indexes",
          instructionsMarkdown: "Choose both.",
          publicConfig: multiVersion.publicConfig,
          assets: [],
        });
      }
      return json({ detail: "not found" }, 404);
    });
    renderEditor();
    const preview = await screen.findByRole("region", { name: "Candidate preview" });
    expect(within(preview).queryByText(/correct/i)).toBeNull();
    expect(await screen.findByDisplayValue("a,b")).toBeTruthy();
    const user = userEvent.setup();
    await user.selectOptions(screen.getByLabelText("Scoring"), "proportional");
    await user.click(screen.getByLabelText("Penalize extra selections"));
    await user.click(screen.getByRole("button", { name: "Save draft" }));
    await waitFor(() => {
      const patched = fetchMock.mock.calls.find((call) => String(call[0]) === "/api/v1/challenge-versions/v-1" && call[1]?.method === "PATCH");
      expect(JSON.parse(String(patched?.[1]?.body))).toMatchObject({
        scoring: "proportional",
        penalizeExtra: true,
        correctOptionIds: ["a", "b"],
      });
    });
  });
});

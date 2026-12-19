import { cleanup, render, screen, within } from "@testing-library/react";
import type { AnchorHTMLAttributes } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/components/query-provider";
import { StaffSessionContext, type Me } from "@/lib/session";

vi.mock("next/navigation", () => ({ useParams: () => ({ challengeId: "c-1" }) }));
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

afterEach(cleanup);

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

describe("ChallengeEditorScreen", () => {
  it("keeps the answer key out of the candidate preview", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const path = String(input);
      if (path === "/api/v1/challenges/c-1") {
        return json({
          id: "c-1",
          slug: "primary-key",
          versions: [{ id: "v-1", versionNumber: 1, state: "draft", type: "single_choice", title: "Primary key" }],
        });
      }
      if (path === "/api/v1/challenge-versions/v-1") {
        return json({
          id: "v-1",
          challengeId: "c-1",
          state: "draft",
          type: "single_choice",
          title: "Primary key",
          instructionsMarkdown: "Choose one.",
          publicConfig: { options: [{ id: "a", markdown: "A column" }, { id: "b", markdown: "A table" }] },
          configuration: { correctOptionIds: ["a"] },
          version: 1,
        });
      }
      if (path === "/api/v1/challenge-versions/v-1:preview") {
        return json({
          id: "v-1",
          type: "single_choice",
          title: "Primary key",
          instructionsMarkdown: "Choose one.",
          publicConfig: { options: [{ id: "a", markdown: "A column" }, { id: "b", markdown: "A table" }] },
        });
      }
      return json({ detail: "not found" }, 404);
    });

    render(
      <QueryProvider>
        <StaffSessionContext.Provider value={{ me, organization: acme, permissions: new Set(me.permissions) }}>
          <ChallengeEditorScreen />
        </StaffSessionContext.Provider>
      </QueryProvider>,
    );

    const preview = await screen.findByRole("region", { name: "Candidate preview" });
    expect(within(preview).getByText("A column")).toBeTruthy();
    expect(within(preview).queryByText("correctOptionIds")).toBeNull();
    expect(within(preview).queryByText("Answer key")).toBeNull();
    expect(screen.getByText("Answer key")).toBeTruthy();
    expect(screen.getByRole("button", { name: "Publish" })).toBeTruthy();
  });
});

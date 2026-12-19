import { cleanup, render, screen } from "@testing-library/react";
import type { AnchorHTMLAttributes } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/components/query-provider";
import { StaffSessionContext, type Me } from "@/lib/session";

vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn() }) }));
vi.mock("next/link", () => ({
  default: ({ href, children, ...props }: AnchorHTMLAttributes<HTMLAnchorElement> & { href: string }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

const { ChallengesScreen } = await import("./challenges-screen");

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

afterEach(cleanup);

function renderScreen() {
  return render(
    <QueryProvider>
      <StaffSessionContext.Provider value={{ me, organization: acme, permissions: new Set(me.permissions) }}>
        <ChallengesScreen />
      </StaffSessionContext.Provider>
    </QueryProvider>,
  );
}

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

describe("ChallengesScreen", () => {
  it("lists challenges without an answer key", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      json({
        data: [
          {
            id: "c-1",
            slug: "primary-key",
            title: "Primary key",
            type: "single_choice",
            state: "draft",
            versionId: "v-1",
            versionNumber: 1,
          },
        ],
        page: { nextCursor: null, limit: 50 },
      }),
    );
    renderScreen();
    expect(await screen.findByRole("cell", { name: "Primary key" })).toBeTruthy();
    expect(screen.queryByText("correctOptionIds")).toBeNull();
    expect(screen.getByRole("link", { name: "New challenge" })).toBeTruthy();
  });
});

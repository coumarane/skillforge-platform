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
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(json({ challengeId: "c-9", versionId: "v-9", state: "draft" }));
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
    });
  });
});

import { describe, expect, it } from "vitest";
import { type Me, shellAccess } from "./session";

const acme = { organizationId: "o-acme", slug: "acme", name: "Acme", roles: ["organization_administrator"] };
const globex = { organizationId: "o-globex", slug: "globex", name: "Globex Research", roles: ["interviewer"] };

function me(overrides: Partial<Me> = {}): Me {
  return {
    userId: "u-1",
    email: "ada@acme.test",
    displayName: "Ada Admin",
    organizationId: acme.organizationId,
    activeOrganization: acme,
    memberships: [acme, globex],
    candidateId: null,
    permissions: [],
    ...overrides,
  };
}

describe("shellAccess", () => {
  it("never opens the staff shell for a candidate session, even with a membership in the slug", () => {
    expect(shellAccess(me({ candidateId: "c-1" }), "acme")).toEqual({ kind: "candidate" });
  });

  it("reports a user without staff memberships", () => {
    expect(shellAccess(me({ memberships: [], activeOrganization: null, organizationId: null }), "acme")).toEqual({ kind: "no-organization" });
  });

  it("treats an organization the user is not in as not found", () => {
    expect(shellAccess(me(), "initech")).toEqual({ kind: "not-found" });
  });

  it("asks before switching to another of the user's organizations", () => {
    expect(shellAccess(me(), "globex")).toEqual({ kind: "switch", target: globex });
    expect(shellAccess(me({ activeOrganization: null, organizationId: null }), "acme")).toEqual({ kind: "switch", target: acme });
  });

  it("opens the active organization", () => {
    expect(shellAccess(me(), "acme")).toEqual({ kind: "ready", organization: acme });
  });
});

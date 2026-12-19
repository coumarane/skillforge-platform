// @vitest-environment node
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import { itemForPath, organizationHref, parseOrganizationPath, safeReturnPath, signInHref, visibleNavigation } from "./navigation";

/** Role permissions read from the API's source, so this test fails when a role changes and the navigation was not reviewed. */
function rolePermissions(): Record<string, string[]> {
  const source = readFileSync(fileURLToPath(new URL("../../api/src/skillforge/permissions.py", import.meta.url)), "utf8");
  const start = source.indexOf("ROLE_PERMISSIONS: dict");
  const block = source.slice(start, source.indexOf("\n}\n", start));
  const roles: Record<string, string[]> = {};
  for (const match of block.matchAll(/"([a-z_]+)": \{([^}]*)\}/g)) {
    roles[match[1]] = [...match[2].matchAll(/"([a-z_.]+)"/g)].map((permission) => permission[1]);
  }
  return roles;
}

const ids = (permissions: string[]) => visibleNavigation(permissions).map((item) => item.id);

describe("visibleNavigation", () => {
  const roles = rolePermissions();

  it("reads every role from permissions.py", () => {
    expect(Object.keys(roles).sort()).toEqual(["auditor", "candidate", "challenge_author", "interviewer", "organization_administrator", "recruiter"]);
  });

  it.each([
    ["organization_administrator", ["overview", "challenges", "events", "candidates", "reports", "members", "teams", "settings", "audit"]],
    ["challenge_author", ["overview", "challenges"]],
    ["recruiter", ["overview", "challenges", "events", "candidates", "reports"]],
    ["interviewer", ["overview", "challenges", "events", "candidates", "reports"]],
    ["auditor", ["overview", "audit"]],
  ])("shows %s only the areas its permissions open", (role, expected) => {
    expect(ids(roles[role])).toEqual(expected);
  });

  it("gives a member with two roles the union", () => {
    expect(ids([...roles.challenge_author, ...roles.auditor])).toEqual(["overview", "challenges", "audit"]);
  });

  it("shows only the overview when no permission is held", () => {
    expect(ids([])).toEqual(["overview"]);
  });
});

describe("itemForPath", () => {
  it.each([
    ["", "overview"],
    ["/", "overview"],
    ["/challenges", "challenges"],
    ["/challenges/123/edit", "challenges"],
    ["/settings", "settings"],
    ["/settings/members", "members"],
    ["/settings/members/42", "members"],
    ["/settings/teams", "teams"],
  ])("maps %j to %s", (path, id) => {
    expect(itemForPath(path)?.id).toBe(id);
  });

  it("returns null for a path outside the navigation", () => {
    expect(itemForPath("/billing")).toBeNull();
    expect(itemForPath("/challengesx")).toBeNull();
  });
});

describe("paths", () => {
  it("parses organization paths", () => {
    expect(parseOrganizationPath("/orgs/acme")).toEqual({ slug: "acme", rest: "" });
    expect(parseOrganizationPath("/orgs/acme/settings/members")).toEqual({ slug: "acme", rest: "/settings/members" });
    expect(parseOrganizationPath("/exam/invite")).toBeNull();
  });

  it("builds organization links", () => {
    expect(organizationHref("acme")).toBe("/orgs/acme");
    expect(organizationHref("acme", "/audit")).toBe("/orgs/acme/audit");
  });

  it.each(["https://evil.test/", "//evil.test/", "/\\evil.test", "javascript:alert(1)", "/a\nb", "", null, undefined])(
    "refuses %j as a return path",
    (value) => {
      expect(safeReturnPath(value)).toBe("/");
    },
  );

  it("keeps a same-origin path with its query", () => {
    expect(safeReturnPath("/orgs/acme/events?status=open")).toBe("/orgs/acme/events?status=open");
  });

  it("builds the sign-in address", () => {
    expect(signInHref()).toBe("/sign-in");
    expect(signInHref("/orgs/acme/audit")).toBe("/sign-in?returnTo=%2Forgs%2Facme%2Faudit");
    expect(signInHref("//evil.test", "expired")).toBe("/sign-in?login_error=expired");
  });
});

/**
 * Staff navigation, filtered by the permissions the API returns for the active organization.
 *
 * Hiding a link is a convenience, not the control: every API route checks the permission again.
 */

export type NavSection = "workspace" | "organization";

export type NavItem = {
  id: string;
  label: string;
  description: string;
  /** Path below /orgs/[slug]; "" is the overview. */
  path: string;
  section: NavSection;
  /** Shown when the user holds any of these. Empty means every staff member. */
  anyOf: readonly string[];
};

export const NAVIGATION: readonly NavItem[] = [
  { id: "overview", label: "Overview", description: "Where to start in this organization.", path: "", section: "workspace", anyOf: [] },
  {
    id: "challenges",
    label: "Challenges",
    description: "Draft, review, publish, archive and duplicate questions as immutable versions.",
    path: "/challenges",
    section: "workspace",
    anyOf: ["challenges.read"],
  },
  {
    id: "events",
    label: "Assessments",
    description: "Build templates, schedule windows and invite candidates.",
    path: "/events",
    section: "workspace",
    anyOf: ["assessments.read"],
  },
  {
    id: "candidates",
    label: "Candidates",
    description: "Create candidate profiles, then withdraw, archive, hold or export them.",
    path: "/candidates",
    section: "workspace",
    anyOf: ["candidates.read"],
  },
  {
    id: "reports",
    label: "Reports",
    description: "Score submissions and publish reports to candidates.",
    path: "/reports",
    section: "workspace",
    anyOf: ["reports.read", "assessments.score"],
  },
  {
    id: "members",
    label: "Members",
    description: "Invite staff, assign roles and suspend access.",
    path: "/settings/members",
    section: "organization",
    anyOf: ["org.members.manage"],
  },
  {
    id: "teams",
    label: "Teams",
    description: "Group staff so scheduling can refer to a team.",
    path: "/settings/teams",
    section: "organization",
    anyOf: ["org.teams.manage"],
  },
  {
    id: "settings",
    label: "Settings",
    description: "Organization profile, branding and retention.",
    path: "/settings",
    section: "organization",
    anyOf: ["org.settings.manage", "org.branding.manage", "org.retention.manage"],
  },
  {
    id: "audit",
    label: "Audit log",
    description: "Who did what, and when, in this organization.",
    path: "/audit",
    section: "organization",
    anyOf: ["org.audit.read"],
  },
];

export const SECTION_LABELS: Record<NavSection, string> = { workspace: "Workspace", organization: "Organization" };

export function allowed(item: NavItem, permissions: ReadonlySet<string> | readonly string[]): boolean {
  const held = permissions instanceof Set ? permissions : new Set(permissions);
  return item.anyOf.length === 0 || item.anyOf.some((permission) => held.has(permission));
}

export function visibleNavigation(permissions: ReadonlySet<string> | readonly string[]): NavItem[] {
  return NAVIGATION.filter((item) => allowed(item, permissions));
}

export function organizationHref(slug: string, path = ""): string {
  return `/orgs/${encodeURIComponent(slug)}${path}`;
}

/** The item a path below /orgs/[slug] belongs to: the longest matching prefix, or null for an unknown path. */
export function itemForPath(rest: string): NavItem | null {
  const normalized = rest.replace(/\/+$/, "");
  let best: NavItem | null = null;
  for (const item of NAVIGATION) {
    const exact = normalized === item.path;
    const nested = item.path !== "" && normalized.startsWith(`${item.path}/`);
    if ((exact || nested) && (best === null || item.path.length > best.path.length)) best = item;
  }
  return best;
}

/** Splits /orgs/<slug>/<rest> into its parts, or null for any other path. */
export function parseOrganizationPath(pathname: string): { slug: string; rest: string } | null {
  const match = /^\/orgs\/([^/]+)(\/.*)?$/.exec(pathname);
  if (!match) return null;
  return { slug: decodeURIComponent(match[1]), rest: match[2] ?? "" };
}

/** Only a same-origin absolute path survives; anything else becomes "/". Mirrors identity.safe_return_path. */
export function safeReturnPath(value: string | null | undefined): string {
  if (!value || !value.startsWith("/") || value.startsWith("//") || value.includes("\\")) return "/";
  if ([...value].some((ch) => ch.charCodeAt(0) < 0x20)) return "/";
  return value;
}

export function signInHref(returnTo?: string | null, loginError?: string | null): string {
  const params = new URLSearchParams();
  const target = safeReturnPath(returnTo);
  if (target !== "/") params.set("returnTo", target);
  if (loginError) params.set("login_error", loginError);
  const query = params.toString();
  return query ? `/sign-in?${query}` : "/sign-in";
}

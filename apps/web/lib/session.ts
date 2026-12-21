import { createContext, useContext } from "react";
import { api } from "@/lib/api";

export type Membership = {
  organizationId: string;
  slug: string;
  name: string;
  roles: string[];
};

/** GET /api/v1/me. The server decides every field; the web app only reads it. */
export type Me = {
  userId: string;
  email: string | null;
  displayName: string;
  organizationId: string | null;
  activeOrganization: Membership | null;
  memberships: Membership[];
  candidateId: string | null;
  permissions: string[];
  /** Present only while the session holds platform permissions (issue #246). */
  platformAccess?: {
    expiresAt: string;
    idleTimeoutMinutes: number;
    recentAuthenticationUntil: string | null;
  } | null;
};

export function fetchMe(): Promise<Me> {
  return api<Me>("/api/v1/me");
}

export async function signOut(): Promise<void> {
  const result = await api<{ logoutUrl: string | null }>(
    "/api/v1/auth/logout",
    { method: "POST" },
  );
  window.location.assign(result.logoutUrl ?? "/sign-in");
}

/** Sets the active organization on the server, then reloads so no state from the previous one survives. */
export async function switchOrganization(
  membership: Membership,
  destination?: string,
): Promise<void> {
  await api("/api/v1/me/organization", {
    method: "POST",
    body: JSON.stringify({ organizationId: membership.organizationId }),
  });
  window.location.assign(
    destination ?? `/orgs/${encodeURIComponent(membership.slug)}`,
  );
}

const ROLE_NAMES: Record<string, string> = {
  organization_administrator: "Organization Administrator",
  challenge_author: "Challenge Author",
  recruiter: "Recruiter",
  interviewer: "Interviewer",
  auditor: "Auditor",
};

export function roleName(key: string): string {
  return ROLE_NAMES[key] ?? key;
}

export type StaffSession = {
  me: Me;
  organization: Membership;
  permissions: ReadonlySet<string>;
};

export const StaffSessionContext = createContext<StaffSession | null>(null);

/** The signed-in staff member and active organization. Only available inside the staff shell. */
export function useStaffSession(): StaffSession {
  const value = useContext(StaffSessionContext);
  if (!value)
    throw new Error("useStaffSession is only available inside the staff shell");
  return value;
}

export type ShellAccess =
  | { kind: "candidate" }
  | { kind: "no-organization" }
  | { kind: "not-found" }
  | { kind: "switch"; target: Membership }
  | { kind: "ready"; organization: Membership };

/**
 * What the staff shell may render for /orgs/<slug>. A candidate session never gets staff navigation,
 * and an organization the user does not belong to looks the same as one that does not exist.
 */
export function shellAccess(me: Me, slug: string): ShellAccess {
  if (me.candidateId) return { kind: "candidate" };
  if (me.memberships.length === 0) return { kind: "no-organization" };
  const target = me.memberships.find((membership) => membership.slug === slug);
  if (!target) return { kind: "not-found" };
  if (me.activeOrganization?.organizationId !== target.organizationId)
    return { kind: "switch", target };
  return { kind: "ready", organization: target };
}

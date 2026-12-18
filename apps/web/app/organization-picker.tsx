"use client";

import { useState } from "react";
import { Wordmark } from "@/components/brand";
import { ThemeToggle } from "@/components/theme-toggle";
import { Button } from "@/components/ui/button";
import { StatusBadge } from "@/components/ui/status";
import { notify } from "@/components/ui/toast";
import { api } from "@/lib/api";

export type Membership = { organizationId: string; slug: string; name: string; roles: string[] };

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

/**
 * Shown after sign-in when the user belongs to two or more organizations, and from the header's
 * "Switch organization". Choosing reloads the page so no state from the previous organization survives.
 */
export function OrganizationPicker({
  displayName,
  memberships,
  activeId,
  onCancel,
  onSignOut,
}: {
  displayName: string;
  memberships: Membership[];
  activeId: string | null;
  onCancel?: () => void;
  onSignOut: () => void;
}) {
  const [pending, setPending] = useState<string | null>(null);

  async function choose(organizationId: string) {
    if (organizationId === activeId) {
      onCancel?.();
      return;
    }
    setPending(organizationId);
    try {
      await api("/api/v1/me/organization", { method: "POST", body: JSON.stringify({ organizationId }) });
      window.location.assign("/");
    } catch (caught) {
      notify.error(caught);
      setPending(null);
    }
  }

  return (
    <main className="flex min-h-screen flex-col px-6 py-8">
      <div className="flex items-center justify-between">
        <Wordmark className="text-sm" />
        <ThemeToggle />
      </div>
      <div className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center py-12">
        <h1 className="text-2xl font-semibold tracking-tight">Choose an organization</h1>
        <p className="mt-2 text-sm text-muted">
          {displayName}, you belong to {memberships.length} organizations. Your role and what you can see depend on the one you choose.
        </p>
        <ul className="mt-8 grid gap-3" aria-label="Organizations">
          {memberships.map((membership) => {
            const active = membership.organizationId === activeId;
            return (
              <li key={membership.organizationId}>
                <button
                  type="button"
                  onClick={() => choose(membership.organizationId)}
                  disabled={pending !== null}
                  aria-current={active || undefined}
                  className="flex w-full items-center justify-between gap-4 rounded-lg border border-border bg-surface px-4 py-3 text-left transition-colors hover:border-border-strong hover:bg-surface-muted focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring disabled:cursor-not-allowed disabled:opacity-60 aria-[current=true]:border-accent"
                >
                  <span className="min-w-0">
                    <span className="block font-medium text-foreground">{membership.name}</span>
                    <span className="mt-0.5 block text-sm text-muted">{membership.roles.map(roleName).join(", ")}</span>
                  </span>
                  {pending === membership.organizationId ? (
                    <StatusBadge tone="info">Opening</StatusBadge>
                  ) : active ? (
                    <StatusBadge tone="success">Current</StatusBadge>
                  ) : null}
                </button>
              </li>
            );
          })}
        </ul>
        <div className="mt-8 flex gap-3">
          {onCancel ? (
            <Button variant="secondary" onClick={onCancel}>
              Back
            </Button>
          ) : null}
          <Button variant="ghost" onClick={onSignOut}>
            Sign out
          </Button>
        </div>
      </div>
    </main>
  );
}

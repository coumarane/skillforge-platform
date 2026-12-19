"use client";

import { useState } from "react";
import { Wordmark } from "@/components/brand";
import { ThemeToggle } from "@/components/theme-toggle";
import { Button } from "@/components/ui/button";
import { StatusBadge } from "@/components/ui/status";
import { notify } from "@/components/ui/toast";
import { type Membership, roleName, signOut, switchOrganization } from "@/lib/session";
import { cn } from "@/lib/utils";

/**
 * The list of organizations, one button each. Choosing one sets it active on the server and reloads
 * into that organization, so no state from the previous one survives.
 */
export function OrganizationList({
  memberships,
  activeId,
  onCurrent,
  destination,
  className,
}: {
  memberships: Membership[];
  activeId: string | null;
  /** Called when the user picks the organization that is already active. */
  onCurrent?: () => void;
  /** Where to go after switching; defaults to the organization's overview. */
  destination?: (membership: Membership) => string;
  className?: string;
}) {
  const [pending, setPending] = useState<string | null>(null);

  async function choose(membership: Membership) {
    if (membership.organizationId === activeId) {
      onCurrent?.();
      return;
    }
    setPending(membership.organizationId);
    try {
      await switchOrganization(membership, destination?.(membership));
    } catch (caught) {
      notify.error(caught);
      setPending(null);
    }
  }

  return (
    <ul className={cn("grid gap-3", className)} aria-label="Organizations">
      {memberships.map((membership) => {
        const active = membership.organizationId === activeId;
        return (
          <li key={membership.organizationId}>
            <button
              type="button"
              onClick={() => choose(membership)}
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
  );
}

/** Full page shown after sign-in when the user belongs to two or more organizations and none is active yet. */
export function OrganizationPicker({
  displayName,
  memberships,
  destination,
}: {
  displayName: string;
  memberships: Membership[];
  destination?: (membership: Membership) => string;
}) {
  const [leaving, setLeaving] = useState(false);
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
        <OrganizationList className="mt-8" memberships={memberships} activeId={null} destination={destination} />
        <div className="mt-8">
          <Button
            variant="ghost"
            pending={leaving}
            onClick={() => {
              setLeaving(true);
              signOut().catch((caught) => {
                notify.error(caught);
                setLeaving(false);
              });
            }}
          >
            Sign out
          </Button>
        </div>
      </div>
    </main>
  );
}

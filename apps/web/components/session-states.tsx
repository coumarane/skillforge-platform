"use client";

import { type ReactNode, useState } from "react";
import { Wordmark } from "@/components/brand";
import { ThemeToggle } from "@/components/theme-toggle";
import { Button } from "@/components/ui/button";
import { ErrorState, Skeleton } from "@/components/ui/state";
import { notify } from "@/components/ui/toast";
import { ApiError } from "@/lib/api";
import { signOut } from "@/lib/session";

/** A page with only the wordmark and theme toggle: no navigation, no organization data. */
export function BarePage({ children }: { children: ReactNode }) {
  return (
    <main className="flex min-h-screen flex-col px-6 py-8">
      <div className="flex items-center justify-between">
        <Wordmark className="text-sm" />
        <ThemeToggle />
      </div>
      <div className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center py-12">{children}</div>
    </main>
  );
}

export function SignOutButton({ variant = "secondary" }: { variant?: "secondary" | "ghost" }) {
  const [pending, setPending] = useState(false);
  return (
    <Button
      variant={variant}
      size="sm"
      pending={pending}
      onClick={() => {
        setPending(true);
        signOut().catch((caught) => {
          notify.error(caught);
          setPending(false);
        });
      }}
    >
      Sign out
    </Button>
  );
}

export function LoadingPage() {
  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[16rem_1fr]" aria-busy="true" aria-label="Loading">
      <div className="hidden border-r border-border bg-surface p-4 lg:block">
        <Skeleton className="h-10 w-full" />
        <Skeleton className="mt-6 h-4 w-24" />
        <Skeleton className="mt-3 h-8 w-full" />
        <Skeleton className="mt-2 h-8 w-full" />
        <Skeleton className="mt-2 h-8 w-full" />
      </div>
      <div className="mx-auto w-full max-w-5xl px-6 py-10">
        <Skeleton className="h-8 w-48" />
        <Skeleton className="mt-4 h-4 w-80" />
        <Skeleton className="mt-10 h-48 w-full" />
      </div>
    </div>
  );
}

export function UnavailablePage({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  return (
    <BarePage>
      <ErrorState
        title="SkillForge is unavailable"
        message="The workspace could not be loaded. Check your connection and try again."
        correlationId={error instanceof ApiError ? error.correlationId : null}
        onRetry={onRetry}
      />
    </BarePage>
  );
}

/** A candidate session reached a staff address. It gets no staff navigation and no organization data. */
export function CandidateNotice() {
  return (
    <BarePage>
      <h1 className="text-2xl font-semibold tracking-tight">This is a candidate session</h1>
      <p className="mt-2 text-sm text-muted">
        You are signed in to take an assessment, so the staff workspace is not available. Return to your assessment from the link in your
        invitation, or sign out.
      </p>
      <div className="mt-8 flex gap-3">
        <SignOutButton />
      </div>
    </BarePage>
  );
}

export function NoOrganizationPage() {
  return (
    <BarePage>
      <ErrorState title="No organization" message="Your account is not active in any organization. Ask your organization administrator for access." />
      <div className="mt-6 flex justify-center">
        <SignOutButton variant="ghost" />
      </div>
    </BarePage>
  );
}

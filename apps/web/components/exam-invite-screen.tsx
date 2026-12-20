"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { Wordmark } from "@/components/brand";
import { ThemeToggle } from "@/components/theme-toggle";
import { ErrorState, Skeleton } from "@/components/ui/state";
import { ApiError, api } from "@/lib/api";
import { examMessages } from "@/lib/messages";

let redeemStarted = false;

export function ExamInviteScreen() {
  const router = useRouter();
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    const token = new URLSearchParams(window.location.search).get("token");
    const stored = sessionStorage.getItem("sf_attempt_id");
    if (!token && stored) {
      router.replace(`/exam/${stored}`);
      return;
    }
    if (!token) {
      setError(new Error(examMessages.missingLink));
      return;
    }
    if (redeemStarted) return;
    redeemStarted = true;
    api<{ assignmentId: string }>("/api/v1/invitations:redeem", {
      method: "POST",
      body: JSON.stringify({ token }),
    })
      .then((redeemed) =>
        api<{ id?: string; attemptId?: string }>("/api/v1/attempts", {
          method: "POST",
          body: JSON.stringify({ assignmentId: redeemed.assignmentId }),
        }),
      )
      .then((started) => {
        const id = started.attemptId || started.id || "";
        sessionStorage.setItem("sf_attempt_id", id);
        window.history.replaceState({}, "", "/exam/invite");
        router.replace(`/exam/${id}`);
      })
      .catch(setError);
  }, [router]);

  return (
    <div className="min-h-screen">
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex max-w-3xl items-center justify-between gap-4 px-6 py-2.5">
          <div className="flex items-center gap-3">
            <Wordmark className="text-sm" />
            <span className="text-xs text-muted">{examMessages.title}</span>
          </div>
          <ThemeToggle />
        </div>
      </header>
      <main className="mx-auto max-w-3xl px-6 py-10">
        {error ? (
          <ErrorState
            title={examMessages.openFailed}
            message={error instanceof Error ? error.message : examMessages.openFailedHint}
            correlationId={error instanceof ApiError ? error.correlationId : null}
          />
        ) : (
          <div aria-busy="true" aria-label={examMessages.opening}>
            <Skeleton className="h-8 w-2/3" />
            <Skeleton className="mt-4 h-4 w-1/2" />
            <Skeleton className="mt-8 h-14 w-full" />
          </div>
        )}
      </main>
    </div>
  );
}

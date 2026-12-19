"use client";

import { useEffect, useState } from "react";
import { Wordmark } from "@/components/brand";
import { ThemeToggle } from "@/components/theme-toggle";
import { Button } from "@/components/ui/button";
import { Card, CardBody } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Radio } from "@/components/ui/input";
import { ErrorState, Skeleton } from "@/components/ui/state";
import { Callout } from "@/components/ui/status";
import { ApiError, api } from "@/lib/api";

let redeemStarted = false;

type Item = {
  id: string;
  title: string;
  instructionsMarkdown: string;
  draftVersion: number;
  publicConfig: { options?: { id: string; markdown: string }[] };
};

type Attempt = {
  id: string;
  state: string;
  serverNow: string;
  serverDeadlineAt: string;
  policy: { tools: string; documentation: string };
  items: Item[];
};

function remainingSeconds(attempt: Attempt, receivedAt: number): number {
  const serverNow = Date.parse(attempt.serverNow);
  const deadline = Date.parse(attempt.serverDeadlineAt);
  if (Number.isNaN(serverNow) || Number.isNaN(deadline)) return 0;
  const elapsed = Math.max(0, Date.now() - receivedAt) / 1000;
  return Math.max(0, Math.round((deadline - serverNow) / 1000 - elapsed));
}

function formatRemaining(seconds: number): string {
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const rest = seconds % 60;
  return `${hours}:${String(minutes).padStart(2, "0")}:${String(rest).padStart(2, "0")}`;
}

function formatDeadline(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  // dateStyle/timeStyle cannot be combined with timeZoneName, so the fields are listed.
  return new Intl.DateTimeFormat(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZoneName: "short",
  }).format(date);
}

export default function ExamPage() {
  const [attempt, setAttempt] = useState<Attempt | null>(null);
  const [receivedAt, setReceivedAt] = useState(0);
  const [remaining, setRemaining] = useState(0);
  const [choice, setChoice] = useState("");
  const [result, setResult] = useState<{ state: string; scoreTotal: string } | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [submitError, setSubmitError] = useState<unknown>(null);

  function acceptAttempt(next: Attempt) {
    setAttempt(next);
    setReceivedAt(Date.now());
    setRemaining(remainingSeconds(next, Date.now()));
  }

  useEffect(() => {
    const token = new URLSearchParams(window.location.search).get("token");
    const stored = sessionStorage.getItem("sf_attempt_id");
    if (!token && stored) {
      api<Attempt>(`/api/v1/attempts/${stored}`).then(acceptAttempt).catch(setError);
      return;
    }
    if (!token) {
      setError(new Error("This page needs the link from your invitation email."));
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
        return api<Attempt>(`/api/v1/attempts/${id}`);
      })
      .then(acceptAttempt)
      .catch(setError);
  }, []);

  useEffect(() => {
    if (!attempt || result) return;
    const tick = window.setInterval(() => {
      setRemaining(remainingSeconds(attempt, receivedAt));
    }, 1000);
    const poll = window.setInterval(() => {
      api<Attempt>(`/api/v1/attempts/${attempt.id}`).then(acceptAttempt).catch(() => undefined);
    }, 5000);
    return () => {
      window.clearInterval(tick);
      window.clearInterval(poll);
    };
  }, [attempt, receivedAt, result]);

  async function submit() {
    if (!attempt) return;
    setSubmitError(null);
    const item = attempt.items[0];
    try {
      await api(`/api/v1/attempts/${attempt.id}/items/${item.id}/draft`, {
        method: "PUT",
        body: JSON.stringify({ draft: { optionId: choice }, draftVersion: item.draftVersion }),
      });
      setResult(await api<{ state: string; scoreTotal: string }>(`/api/v1/attempts/${attempt.id}:submit`, { method: "POST" }));
    } catch (caught) {
      setSubmitError(caught);
      throw caught;
    }
  }

  const item = attempt?.items[0];

  return (
    <div className="min-h-screen">
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex max-w-3xl items-center justify-between gap-4 px-6 py-2.5">
          <div className="flex items-center gap-3">
            <Wordmark className="text-sm" />
            <span className="text-xs text-muted">Examination</span>
          </div>
          <div className="flex items-center gap-4">
            {attempt ? (
              <p className="text-sm">
                <span className="text-muted">Remaining </span>
                <span className="font-mono">{formatRemaining(remaining)}</span>
                <span className="text-muted"> · Ends </span>
                <time dateTime={attempt.serverDeadlineAt} className="font-mono">
                  {formatDeadline(attempt.serverDeadlineAt)}
                </time>
              </p>
            ) : null}
            <ThemeToggle />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-3xl px-6 py-10">
        {error ? (
          <ErrorState
            title="We couldn't open this assessment"
            message={error instanceof Error ? error.message : "Please use the link from your invitation email again."}
            correlationId={error instanceof ApiError ? error.correlationId : null}
          />
        ) : !attempt || !item ? (
          <div aria-busy="true" aria-label="Opening your invitation">
            <Skeleton className="h-8 w-2/3" />
            <Skeleton className="mt-4 h-4 w-1/2" />
            <Skeleton className="mt-8 h-14 w-full" />
            <Skeleton className="mt-3 h-14 w-full" />
          </div>
        ) : result ? (
          <Callout tone="success" title="Your answers were submitted">
            <p>
              Status: {result.state}. Score {result.scoreTotal}.
            </p>
            <p className="mt-2 text-muted">
              Attempt id <code className="font-mono text-xs">{attempt.id}</code>. You can close this page.
            </p>
          </Callout>
        ) : (
          <>
            <p className="text-xs font-medium tracking-wide text-muted uppercase">Question 1 of {attempt.items.length}</p>
            <h1 className="mt-2 text-2xl font-semibold tracking-tight">{item.title}</h1>
            <p className="mt-3 text-foreground">{item.instructionsMarkdown}</p>
            <Card className="mt-6">
              <CardBody>
                <h2 className="text-sm font-semibold">Assessment rules</h2>
                <p className="mt-2 text-sm text-foreground">{attempt.policy.tools}</p>
                <p className="mt-1 text-sm text-foreground">{attempt.policy.documentation}</p>
                <p className="mt-2 text-xs text-muted">Phase 1 records these rules. It does not block external websites.</p>
              </CardBody>
            </Card>

            <Card className="mt-6">
              <CardBody>
                <fieldset className="grid gap-2">
                  <legend className="sr-only">Answer</legend>
                  {item.publicConfig.options?.map((option) => (
                    <label
                      key={option.id}
                      className="flex cursor-pointer items-center gap-3 rounded-md border border-border px-4 py-3 has-checked:border-accent has-checked:bg-info-subtle hover:bg-surface-muted"
                    >
                      <Radio name="choice" value={option.id} checked={choice === option.id} onChange={() => setChoice(option.id)} />
                      <span>{option.markdown}</span>
                    </label>
                  ))}
                </fieldset>
              </CardBody>
            </Card>

            {submitError ? (
              <Callout tone="danger" title="Your answers were not submitted" className="mt-6">
                {submitError instanceof Error ? submitError.message : "Please try again."}
                {submitError instanceof ApiError && submitError.correlationId ? (
                  <span className="mt-1 block font-mono text-xs text-muted">Correlation id {submitError.correlationId}</span>
                ) : null}
              </Callout>
            ) : null}

            <div className="mt-6 flex items-center gap-3">
              <ConfirmDialog
                trigger={<Button disabled={!choice}>Submit answers</Button>}
                title="Submit your answers?"
                description="You can't change your answers after you submit."
                confirmLabel="Submit"
                onConfirm={submit}
              />
              {!choice ? <p className="text-sm text-muted">Choose an answer to submit.</p> : null}
            </div>
          </>
        )}
      </main>
    </div>
  );
}

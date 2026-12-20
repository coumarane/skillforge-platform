"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";
import { Wordmark } from "@/components/brand";
import { Markdown } from "@/components/markdown";
import { ThemeToggle } from "@/components/theme-toggle";
import { Button } from "@/components/ui/button";
import { Card, CardBody } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Checkbox, Radio, Textarea } from "@/components/ui/input";
import { ErrorState, Skeleton } from "@/components/ui/state";
import { Callout } from "@/components/ui/status";
import { ApiError, api, idempotencyKeyFor, releaseIdempotencyKey } from "@/lib/api";
import { formatDateTime } from "@/lib/dates";
import { formatRemaining, remainingSeconds } from "@/lib/deadline";
import { examMessages } from "@/lib/messages";
import { fetchMe } from "@/lib/session";

type Draft = { optionId?: string; optionIds?: string[]; text?: string };

type AssetRow = { id: string; kind: string; visibility: string; mediaType: string; byteSize: number };

type Item = {
  id: string;
  position: number;
  title: string;
  type: string;
  instructionsMarkdown: string;
  draft: Draft | null;
  draftVersion: number;
  publicConfig: { options?: { id: string; markdown: string }[] };
  assets?: AssetRow[];
};

type Attempt = {
  id: string;
  state: string;
  serverNow: string;
  serverDeadlineAt: string;
  policy: { tools: string; documentation: string };
  items: Item[];
};

type SaveState = "idle" | "saving" | "saved" | "offline" | "conflict";

async function downloadCandidateExport(candidateId: string) {
  const csrf = document.cookie
    .split("; ")
    .find((part) => part.startsWith("sf_csrf="))
    ?.slice("sf_csrf=".length);
  const path = `/api/v1/candidates/${candidateId}:export`;
  const body = "{}";
  const response = await fetch(path, {
    method: "POST",
    credentials: "include",
    headers: {
      "content-type": "application/json",
      "x-csrf-token": decodeURIComponent(csrf || ""),
      "idempotency-key": idempotencyKeyFor("POST", path, body),
    },
    body,
  });
  if (!response.ok) {
    throw new ApiError(`Request failed (${response.status})`, response.status, response.headers.get("x-correlation-id"));
  }
  releaseIdempotencyKey("POST", path, body);
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `my-data-${candidateId}.json`;
  link.click();
  URL.revokeObjectURL(url);
}

async function downloadAsset(asset: AssetRow) {
  const response = await fetch(`/api/v1/assets/${asset.id}`, { credentials: "include" });
  if (!response.ok) {
    throw new ApiError(`Request failed (${response.status})`, response.status, response.headers.get("x-correlation-id"));
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = asset.kind;
  link.click();
  URL.revokeObjectURL(url);
}

function answered(item: Item, draft: Draft | undefined): boolean {
  const value = draft ?? item.draft ?? {};
  if (item.type === "multiple_choice") return (value.optionIds ?? []).length > 0;
  if (item.type === "free_text" || item.type === "scenario") return Boolean(value.text?.trim());
  return Boolean(value.optionId);
}

export function ExamShell() {
  const params = useParams<{ attemptId: string }>();
  const attemptId = params.attemptId;
  const queryClient = useQueryClient();
  const [index, setIndex] = useState(0);
  const [answers, setAnswers] = useState<Record<string, Draft>>({});
  const [versions, setVersions] = useState<Record<string, number>>({});
  const [receivedAt, setReceivedAt] = useState(0);
  const [remaining, setRemaining] = useState(0);
  const [saveState, setSaveState] = useState<SaveState>("idle");
  const [assetError, setAssetError] = useState<string | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);
  const [result, setResult] = useState<{ state: string } | null>(null);
  const timers = useRef<Record<string, number>>({});
  const dirty = useRef<Record<string, boolean>>({});

  const attemptQuery = useQuery({
    queryKey: ["attempt", attemptId],
    queryFn: () => api<Attempt>(`/api/v1/attempts/${attemptId}`),
    refetchInterval: 15_000,
  });
  const meQuery = useQuery({
    queryKey: ["me"],
    queryFn: fetchMe,
  });

  const attempt = attemptQuery.data;

  useEffect(() => {
    if (!attempt) return;
    setReceivedAt(Date.now());
    const nextRemaining = remainingSeconds(attempt.serverNow, attempt.serverDeadlineAt, Date.now());
    setRemaining(nextRemaining);
    setAnswers((current) => {
      const next = { ...current };
      for (const item of attempt.items) {
        if (!dirty.current[item.id]) next[item.id] = item.draft ?? {};
      }
      return next;
    });
    setVersions((current) => {
      const next = { ...current };
      for (const item of attempt.items) {
        if (!dirty.current[item.id]) next[item.id] = item.draftVersion;
      }
      return next;
    });
    if (attempt.state !== "in_progress") setResult({ state: attempt.state });
  }, [attempt]);

  useEffect(() => {
    if (!attempt || result) return;
    const tick = window.setInterval(() => {
      setRemaining(remainingSeconds(attempt.serverNow, attempt.serverDeadlineAt, receivedAt || Date.now()));
    }, 1000);
    const onFocus = () => {
      void attemptQuery.refetch();
    };
    window.addEventListener("focus", onFocus);
    return () => {
      window.clearInterval(tick);
      window.removeEventListener("focus", onFocus);
    };
  }, [attempt, attemptQuery, receivedAt, result]);

  const expired = Boolean(attempt && (attempt.state === "expired" || remaining <= 0));
  const item = attempt?.items[index];
  const current = item ? (answers[item.id] ?? item.draft ?? {}) : {};

  async function persist(target: Item, draft: Draft) {
    setSaveState("saving");
    try {
      const saved = await api<{ draftVersion: number }>(`/api/v1/attempts/${attemptId}/items/${target.id}/draft`, {
        method: "PUT",
        body: JSON.stringify({ draft, draftVersion: versions[target.id] ?? target.draftVersion }),
      });
      dirty.current[target.id] = false;
      setVersions((currentVersions) => ({ ...currentVersions, [target.id]: saved.draftVersion }));
      setSaveState("saved");
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        dirty.current[target.id] = false;
        setSaveState("conflict");
        await queryClient.invalidateQueries({ queryKey: ["attempt", attemptId] });
        return;
      }
      setSaveState("offline");
      throw error;
    }
  }

  function queueSave(target: Item, draft: Draft) {
    dirty.current[target.id] = true;
    setAnswers((currentAnswers) => ({ ...currentAnswers, [target.id]: draft }));
    window.clearTimeout(timers.current[target.id]);
    timers.current[target.id] = window.setTimeout(() => {
      void persist(target, draft).catch(() => undefined);
    }, 500);
  }

  const submit = useMutation({
    mutationFn: async () => {
      if (!attempt) return;
      for (const row of attempt.items) {
        window.clearTimeout(timers.current[row.id]);
        if (dirty.current[row.id]) await persist(row, answers[row.id] ?? row.draft ?? {});
      }
      return api<{ state: string }>(`/api/v1/attempts/${attempt.id}:submit`, { method: "POST" });
    },
    onSuccess: (submitted) => {
      if (submitted) setResult(submitted);
    },
  });

  const allAnswered = useMemo(
    () => Boolean(attempt?.items.every((row) => answered(row, answers[row.id]))),
    [answers, attempt],
  );

  if (attemptQuery.isPending) {
    return (
      <ExamFrame>
        <div aria-busy="true" aria-label={examMessages.opening}>
          <Skeleton className="h-8 w-2/3" />
          <Skeleton className="mt-4 h-4 w-1/2" />
          <Skeleton className="mt-8 h-14 w-full" />
        </div>
      </ExamFrame>
    );
  }
  if (attemptQuery.isError || !attempt || !item) {
    return (
      <ExamFrame>
        <ErrorState
          title={examMessages.openFailed}
          message={attemptQuery.error instanceof ApiError ? attemptQuery.error.message : examMessages.openFailedHint}
          correlationId={attemptQuery.error instanceof ApiError ? attemptQuery.error.correlationId : null}
          onRetry={() => void attemptQuery.refetch()}
        />
      </ExamFrame>
    );
  }

  const submitted = result && result.state !== "expired" && result.state !== "in_progress";

  return (
    <ExamFrame
      remaining={remaining}
      deadline={attempt.serverDeadlineAt}
      warning={remaining > 0 && remaining < 300}
    >
      {meQuery.data?.candidateId ? (
        <Card className="mb-6">
          <CardBody>
            <h2 className="text-sm font-semibold">{examMessages.exportData}</h2>
            <p className="mt-2 text-sm text-muted">{examMessages.exportHint}</p>
            <Button
              className="mt-3"
              variant="secondary"
              onClick={() => {
                const candidateId = meQuery.data?.candidateId;
                if (!candidateId) return;
                setExportError(null);
                void downloadCandidateExport(candidateId).catch(() => setExportError(examMessages.exportFailed));
              }}
            >
              {examMessages.exportData}
            </Button>
            {exportError ? <p className="mt-2 text-sm text-danger">{exportError}</p> : null}
          </CardBody>
        </Card>
      ) : null}
      {submitted ? (
        <Callout tone="success" title={examMessages.submitted}>
          <p>
            Status: {result.state}. {examMessages.submittedHint}
          </p>
          <p className="mt-2">
            <Link href={`/exam/${attemptId}/report`} className="text-accent underline">
              {examMessages.viewReport}
            </Link>
          </p>
        </Callout>
      ) : expired || attempt.state === "expired" ? (
        <Callout tone="danger" title={examMessages.expired}>
          {examMessages.expiredHint}
        </Callout>
      ) : (
        <>
          <p className="text-xs font-medium tracking-wide text-muted uppercase">
            {examMessages.question} {index + 1} {examMessages.of} {attempt.items.length}
          </p>
          <h1 className="mt-2 text-2xl font-semibold tracking-tight">{item.title}</h1>
          <Markdown source={item.instructionsMarkdown} className="mt-3 text-foreground" />
          {(item.assets ?? []).length > 0 ? (
            <Card className="mt-6">
              <CardBody>
                <h2 className="text-sm font-semibold">{examMessages.assets}</h2>
                <ul className="mt-3 grid gap-2">
                  {(item.assets ?? []).map((asset) => (
                    <li key={asset.id} className="flex flex-wrap items-center gap-3 text-sm">
                      <span>
                        {asset.kind} · {asset.mediaType}
                      </span>
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => {
                          setAssetError(null);
                          void downloadAsset(asset).catch((error: unknown) => {
                            setAssetError(error instanceof Error ? error.message : examMessages.downloadFailed);
                          });
                        }}
                      >
                        {examMessages.downloadAsset} {asset.kind}
                      </Button>
                    </li>
                  ))}
                </ul>
                {assetError ? <p className="mt-3 text-sm text-danger">{assetError}</p> : null}
              </CardBody>
            </Card>
          ) : null}
          <Card className="mt-6">
            <CardBody>
              <h2 className="text-sm font-semibold">{examMessages.rules}</h2>
              <p className="mt-2 text-sm text-foreground">{attempt.policy.tools}</p>
              <p className="mt-1 text-sm text-foreground">{attempt.policy.documentation}</p>
              <p className="mt-2 text-xs text-muted">{examMessages.rulesNote}</p>
            </CardBody>
          </Card>
          <Card className="mt-6">
            <CardBody>
              <ItemAnswer item={item} draft={current} onChange={(draft) => queueSave(item, draft)} />
              <p className="mt-3 text-sm text-muted" aria-live="polite">
                {saveState === "saving"
                  ? examMessages.saving
                  : saveState === "saved"
                    ? examMessages.saved
                    : saveState === "offline"
                      ? examMessages.offline
                      : saveState === "conflict"
                        ? examMessages.conflict
                        : null}
              </p>
            </CardBody>
          </Card>
          {submit.error ? (
            <Callout tone="danger" title={examMessages.submitFailed} className="mt-6">
              {submit.error instanceof Error ? submit.error.message : examMessages.submitFailed}
            </Callout>
          ) : null}
          <div className="mt-6 flex flex-wrap items-center gap-3">
            <Button variant="secondary" disabled={index === 0} onClick={() => setIndex((value) => value - 1)}>
              {examMessages.previous}
            </Button>
            <Button
              variant="secondary"
              disabled={index >= attempt.items.length - 1}
              onClick={() => setIndex((value) => value + 1)}
            >
              {examMessages.next}
            </Button>
            <ConfirmDialog
              trigger={<Button disabled={!allAnswered || expired}>{examMessages.submit}</Button>}
              title={examMessages.submitTitle}
              description={examMessages.submitBody}
              confirmLabel={examMessages.confirm}
              onConfirm={() => submit.mutateAsync()}
            />
            {!allAnswered ? <p className="text-sm text-muted">{examMessages.unanswered}</p> : null}
          </div>
        </>
      )}
    </ExamFrame>
  );
}

function ExamFrame({
  children,
  remaining,
  deadline,
  warning,
}: {
  children: React.ReactNode;
  remaining?: number;
  deadline?: string;
  warning?: boolean;
}) {
  return (
    <div className="min-h-screen">
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex max-w-3xl flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-2.5 sm:px-6">
          <div className="flex items-center gap-3">
            <Wordmark className="text-sm" />
            <span className="text-xs text-muted">{examMessages.title}</span>
          </div>
          <div className="flex min-w-0 flex-wrap items-center gap-x-4 gap-y-1">
            {deadline && remaining !== undefined ? (
              <p className={warning ? "text-sm text-warning" : "text-sm"}>
                <span className="text-muted">{examMessages.remaining} </span>
                <span className="font-mono">{formatRemaining(remaining)}</span>
                <span className="text-muted"> · {examMessages.ends} </span>
                <time dateTime={deadline} className="font-mono">
                  {formatDateTime(deadline)}
                </time>
                {warning ? <span className="sr-only"> {examMessages.timeShort}</span> : null}
              </p>
            ) : null}
            <ThemeToggle />
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-3xl px-4 py-8 sm:px-6 sm:py-10">{children}</main>
    </div>
  );
}

function ItemAnswer({ item, draft, onChange }: { item: Item; draft: Draft; onChange: (draft: Draft) => void }) {
  if (item.type === "free_text" || item.type === "scenario") {
    return (
      <label className="grid gap-2">
        <span className="text-sm font-medium">{examMessages.answer}</span>
        <Textarea value={draft.text ?? ""} onChange={(event) => onChange({ text: event.target.value })} />
      </label>
    );
  }
  if (item.type === "true_false") {
    return (
      <fieldset className="grid gap-2">
        <legend className="sr-only">{examMessages.answer}</legend>
        {(["true", "false"] as const).map((value) => (
          <label key={value} className="flex cursor-pointer items-center gap-3 rounded-md border border-border px-4 py-3">
            <Radio name={`answer-${item.id}`} value={value} checked={draft.optionId === value} onChange={() => onChange({ optionId: value })} />
            <span>{value === "true" ? examMessages.trueLabel : examMessages.falseLabel}</span>
          </label>
        ))}
      </fieldset>
    );
  }
  if (item.type === "multiple_choice") {
    const selected = new Set(draft.optionIds ?? []);
    return (
      <fieldset className="grid gap-2">
        <legend className="sr-only">{examMessages.answer}</legend>
        {item.publicConfig.options?.map((option) => (
          <label key={option.id} className="flex cursor-pointer items-center gap-3 rounded-md border border-border px-4 py-3">
            <Checkbox
              checked={selected.has(option.id)}
              onChange={() => {
                const next = new Set(selected);
                if (next.has(option.id)) next.delete(option.id);
                else next.add(option.id);
                onChange({ optionIds: [...next] });
              }}
            />
            <Markdown inline source={option.markdown} />
          </label>
        ))}
      </fieldset>
    );
  }
  return (
    <fieldset className="grid gap-2">
      <legend className="sr-only">{examMessages.answer}</legend>
      {item.publicConfig.options?.map((option) => (
        <label
          key={option.id}
          className="flex cursor-pointer items-center gap-3 rounded-md border border-border px-4 py-3 has-checked:border-accent has-checked:bg-info-subtle hover:bg-surface-muted"
        >
          <Radio
            name={`answer-${item.id}`}
            value={option.id}
            checked={draft.optionId === option.id}
            onChange={() => onChange({ optionId: option.id })}
          />
          <Markdown inline source={option.markdown} />
        </label>
      ))}
    </fieldset>
  );
}

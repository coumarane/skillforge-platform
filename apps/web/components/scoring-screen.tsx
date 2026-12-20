"use client";

import { useMutation, useQueries, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { PageHeader } from "@/components/page-header";
import { ReportSnapshotView } from "@/components/report-snapshot";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input, Textarea } from "@/components/ui/input";
import { ErrorState, Skeleton } from "@/components/ui/state";
import { Callout, StatusBadge } from "@/components/ui/status";
import { notify } from "@/components/ui/toast";
import { ApiError, api } from "@/lib/api";
import { reportMessages } from "@/lib/messages";
import { organizationHref } from "@/lib/navigation";
import { answerText, automatedEvaluations, evidenceText, officialReview, rubricComplete, type ItemEvaluations, type ReportView } from "@/lib/report";
import { useStaffSession } from "@/lib/session";

type AttemptItem = {
  id: string;
  title: string;
  type: string;
  instructionsMarkdown: string;
  draft: { text?: string; optionId?: string; optionIds?: string[] } | null;
};

type Attempt = { id: string; state: string; items: AttemptItem[] };

export function ScoringScreen() {
  const params = useParams<{ attemptId: string }>();
  const attemptId = params.attemptId;
  const { organization, permissions } = useStaffSession();
  const queryClient = useQueryClient();
  const canScore = permissions.has("assessments.score");
  const canMonitor = permissions.has("assessments.monitor");
  const canPublish = permissions.has("reports.publish");
  const canOpen = canScore || canMonitor;
  const [scores, setScores] = useState<Record<string, string>>({});
  const [comments, setComments] = useState<Record<string, string>>({});

  const attempt = useQuery({
    queryKey: ["org", organization.slug, "attempts", attemptId],
    queryFn: () => api<Attempt>(`/api/v1/attempts/${attemptId}`),
    enabled: canOpen,
  });
  const evaluationQueries = useQueries({
    queries: (attempt.data?.items ?? []).map((item) => ({
      queryKey: ["org", organization.slug, "attempts", attemptId, "items", item.id, "evaluations"],
      queryFn: () => api<ItemEvaluations>(`/api/v1/attempts/${attemptId}/items/${item.id}/evaluations`),
      enabled: canOpen && Boolean(attempt.data),
    })),
  });
  const report = useQuery({
    queryKey: ["org", organization.slug, "attempts", attemptId, "report"],
    queryFn: async () => {
      try {
        return await api<ReportView>(`/api/v1/attempts/${attemptId}/report`);
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) return null;
        throw error;
      }
    },
    enabled: canOpen && Boolean(attempt.data),
  });

  const evaluations = evaluationQueries.map((query) => query.data).filter((row): row is ItemEvaluations => Boolean(row));
  const complete = rubricComplete(evaluations) && evaluations.length === (attempt.data?.items.length ?? 0);
  const published = report.data?.state === "published";
  const publishReady = Boolean(complete && report.data && !published);

  const save = useMutation({
    mutationFn: ({ itemId, criterionId }: { itemId: string; criterionId: string }) =>
      api("/api/v1/manual-reviews", {
        method: "POST",
        body: JSON.stringify({
          attemptId,
          itemId,
          criterionId,
          score: scores[criterionId],
          comments: comments[criterionId] ?? "",
        }),
      }),
    onSuccess: async () => {
      notify.success(reportMessages.saved);
      await queryClient.invalidateQueries({ queryKey: ["org", organization.slug, "attempts", attemptId] });
    },
  });
  const publish = useMutation({
    mutationFn: () => api(`/api/v1/attempts/${attemptId}/report:publish`, { method: "POST" }),
    onSuccess: async () => {
      notify.success(reportMessages.published);
      await queryClient.invalidateQueries({ queryKey: ["org", organization.slug, "attempts", attemptId, "report"] });
    },
  });

  if (!canOpen) {
    return <ErrorState title={reportMessages.notFound} />;
  }
  if (attempt.isPending || evaluationQueries.some((query) => query.isPending) || report.isPending) {
    return (
      <div aria-busy="true" className="grid gap-3">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-24" />
      </div>
    );
  }
  if (attempt.isError || !attempt.data) {
    return (
      <ErrorState
        title={reportMessages.notFound}
        message={attempt.error instanceof ApiError ? attempt.error.message : undefined}
        correlationId={attempt.error instanceof ApiError ? attempt.error.correlationId : null}
        onRetry={() => void attempt.refetch()}
      />
    );
  }

  return (
    <div className="grid gap-6">
      <PageHeader
        title={reportMessages.title}
        description={attempt.data.state}
        actions={published ? <StatusBadge tone="success">{reportMessages.publishedState}</StatusBadge> : <StatusBadge>{reportMessages.draft}</StatusBadge>}
      />
      <Link href={organizationHref(organization.slug, "/reports")} className="text-sm text-accent underline">
        {reportMessages.back}
      </Link>
      {!canScore ? <Callout tone="info" title={reportMessages.readOnly} /> : null}
      {attempt.data.items.map((item, index) => {
        const itemEvaluations = evaluations.find((row) => row.itemId === item.id);
        const text = answerText(item.draft);
        return (
          <Card key={item.id}>
            <CardHeader title={`${index + 1}. ${item.title}`} description={item.instructionsMarkdown} />
            <CardBody className="grid gap-4">
              <div>
                <h3 className="text-sm font-semibold">{reportMessages.answer}</h3>
                <p className="mt-2 whitespace-pre-wrap text-sm">{text || reportMessages.noAnswer}</p>
              </div>
              {itemEvaluations
                ? automatedEvaluations(itemEvaluations).map((row) => {
                    const criterion = itemEvaluations.criteria.find((itemCriterion) => itemCriterion.id === row.criterionId);
                    return (
                      <div key={row.id} className="grid gap-1 rounded-md border border-border p-3 text-sm">
                        <h3 className="font-semibold">
                          {reportMessages.automated}: {criterion?.name ?? row.criterionKey}
                        </h3>
                        <p>
                          {reportMessages.score}: {row.score ?? "—"} / {row.maxScore ?? criterion?.maxScore ?? "—"}
                        </p>
                        <p>
                          {reportMessages.strategy}: {row.strategyKey}
                        </p>
                        <p>
                          {reportMessages.strategyVersion}: {row.strategyVersion}
                        </p>
                        <p>
                          {reportMessages.evidence}: {evidenceText(row.evidence) || "—"}
                        </p>
                      </div>
                    );
                  })
                : null}
              {itemEvaluations && automatedEvaluations(itemEvaluations).length === 0 && item.type !== "free_text" && item.type !== "scenario" ? (
                <p className="text-sm text-muted">{reportMessages.pendingScore}</p>
              ) : null}
              {itemEvaluations?.criteria
                .filter((criterion) => criterion.strategyKey === "manual_rubric")
                .map((criterion) => {
                  const official = officialReview(itemEvaluations, criterion.id);
                  return (
                    <form
                      key={criterion.id}
                      className="grid gap-3 rounded-md border border-border p-3"
                      onSubmit={(event) => {
                        event.preventDefault();
                        if (!canScore) return;
                        save.mutate({ itemId: item.id, criterionId: criterion.id });
                      }}
                    >
                      <h3 className="text-sm font-semibold">
                        {reportMessages.rubric}: {criterion.name}
                      </h3>
                      {official ? (
                        <p className="text-sm">
                          {reportMessages.official}: {official.score} / {criterion.maxScore}
                          {official.comments ? ` — ${official.comments}` : ""}
                        </p>
                      ) : null}
                      <Field label={`${reportMessages.score} (0–${criterion.maxScore})`}>
                        <Input
                          inputMode="decimal"
                          value={scores[criterion.id] ?? (official ? String(official.score) : "")}
                          onChange={(event) => setScores((current) => ({ ...current, [criterion.id]: event.target.value }))}
                          disabled={!canScore || published}
                          required
                        />
                      </Field>
                      <Field label={reportMessages.comments}>
                        <Textarea
                          value={comments[criterion.id] ?? official?.comments ?? ""}
                          onChange={(event) => setComments((current) => ({ ...current, [criterion.id]: event.target.value }))}
                          disabled={!canScore || published}
                        />
                      </Field>
                      {canScore && !published ? (
                        <Button type="submit" pending={save.isPending}>
                          {reportMessages.saveScore}
                        </Button>
                      ) : null}
                    </form>
                  );
                })}
            </CardBody>
          </Card>
        );
      })}
      {!complete ? <Callout tone="warning" title={reportMessages.publishBlocked} /> : null}
      {canPublish ? (
        <Button type="button" disabled={!publishReady} pending={publish.isPending} onClick={() => publish.mutate()}>
          {reportMessages.publish}
        </Button>
      ) : null}
      {published && report.data ? (
        <>
          <ReportSnapshotView snapshot={report.data.snapshot} scoreLabel={reportMessages.scoreTotal} skillsLabel={reportMessages.skills} />
          <a className="text-sm text-accent underline" href={`/api/v1/attempts/${attemptId}/report.csv`}>
            {reportMessages.downloadCsv}
          </a>
        </>
      ) : report.data ? (
        <ReportSnapshotView snapshot={report.data.snapshot} scoreLabel={reportMessages.scoreTotal} skillsLabel={reportMessages.skills} />
      ) : null}
      {save.isError ? (
        <ErrorState message={save.error instanceof ApiError ? save.error.message : undefined} correlationId={save.error instanceof ApiError ? save.error.correlationId : null} />
      ) : null}
      {publish.isError ? (
        <ErrorState
          message={publish.error instanceof ApiError ? publish.error.message : undefined}
          correlationId={publish.error instanceof ApiError ? publish.error.correlationId : null}
        />
      ) : null}
    </div>
  );
}

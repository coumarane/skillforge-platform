"use client";

import { useQuery } from "@tanstack/react-query";
import { Wordmark } from "@/components/brand";
import { ReportSnapshotView } from "@/components/report-snapshot";
import { ThemeToggle } from "@/components/theme-toggle";
import { ErrorState, Skeleton } from "@/components/ui/state";
import { Callout } from "@/components/ui/status";
import { ApiError, api } from "@/lib/api";
import { examMessages } from "@/lib/messages";
import type { ReportView } from "@/lib/report";

export function ExamReport({ attemptId }: { attemptId: string }) {
  const report = useQuery({
    queryKey: ["attempt", attemptId, "report"],
    queryFn: async () => {
      try {
        return await api<ReportView>(`/api/v1/attempts/${attemptId}/report`);
      } catch (error) {
        if (error instanceof ApiError && error.status === 404) return null;
        throw error;
      }
    },
    refetchInterval: 15_000,
  });

  return (
    <div className="min-h-screen bg-background text-foreground">
      <header className="flex items-center justify-between border-b border-border px-4 py-3">
        <Wordmark />
        <ThemeToggle />
      </header>
      <main className="mx-auto grid max-w-3xl gap-4 px-4 py-8">
        <h1 className="text-2xl font-semibold">{examMessages.reportTitle}</h1>
        {report.isPending ? (
          <div aria-busy="true">
            <Skeleton className="h-24" />
          </div>
        ) : report.isError ? (
          <ErrorState
            message={report.error instanceof ApiError ? report.error.message : undefined}
            correlationId={report.error instanceof ApiError ? report.error.correlationId : null}
            onRetry={() => void report.refetch()}
          />
        ) : report.data ? (
          <ReportSnapshotView
            snapshot={report.data.snapshot}
            scoreLabel={examMessages.reportScore}
            skillsLabel={examMessages.reportSkills}
            strengthsLabel={examMessages.reportStrengths}
            weaknessesLabel={examMessages.reportWeaknesses}
            commentsLabel={examMessages.reportComments}
            emptySkillsLabel={examMessages.reportEmptySkills}
          />
        ) : (
          <Callout tone="info" title={examMessages.reportPending}>
            {examMessages.reportPendingHint}
          </Callout>
        )}
      </main>
    </div>
  );
}

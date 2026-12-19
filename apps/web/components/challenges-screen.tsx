"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { PageHeader } from "@/components/page-header";
import { Button, buttonVariants } from "@/components/ui/button";
import { DataTable } from "@/components/ui/data-table";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/state";
import { StatusBadge } from "@/components/ui/status";
import { ApiError, api } from "@/lib/api";
import { challengeMessages } from "@/lib/messages";
import { organizationHref } from "@/lib/navigation";
import { useStaffSession } from "@/lib/session";

type ChallengeRow = {
  id: string;
  slug: string;
  title: string;
  type: string;
  state: string;
  versionId: string;
  versionNumber: number;
};

type Page<T> = { data: T[]; page: { nextCursor: string | null; limit: number } };

function typeLabel(type: string) {
  if (type === "single_choice") return challengeMessages.typeSingle;
  if (type === "multiple_choice") return challengeMessages.typeMultiple;
  if (type === "true_false") return challengeMessages.typeTrueFalse;
  if (type === "free_text") return challengeMessages.typeFreeText;
  if (type === "scenario") return challengeMessages.typeScenario;
  return type;
}

function stateBadge(state: string) {
  if (state === "published") return { tone: "success" as const, label: challengeMessages.statePublished };
  if (state === "in_review") return { tone: "info" as const, label: challengeMessages.stateReview };
  if (state === "archived") return { tone: "warning" as const, label: challengeMessages.stateArchived };
  return { tone: "neutral" as const, label: challengeMessages.stateDraft };
}

export function ChallengesScreen() {
  const { organization, permissions } = useStaffSession();
  const router = useRouter();
  const canWrite = permissions.has("challenges.write");
  const query = useQuery({
    queryKey: ["org", organization.slug, "challenges"],
    queryFn: () => api<Page<ChallengeRow>>("/api/v1/challenges"),
  });

  const rows = query.data?.data ?? [];

  return (
    <div className="grid gap-6">
      <PageHeader
        title={challengeMessages.title}
        description={challengeMessages.description}
        actions={
          canWrite ? (
            <Link href={organizationHref(organization.slug, "/challenges/new")} className={buttonVariants()}>
              {challengeMessages.create}
            </Link>
          ) : null
        }
      />
      {query.isPending ? (
        <div aria-busy="true" className="grid gap-2">
          <Skeleton className="h-10" />
          <Skeleton className="h-10" />
        </div>
      ) : query.isError ? (
        <ErrorState
          message={query.error instanceof ApiError ? query.error.message : undefined}
          correlationId={query.error instanceof ApiError ? query.error.correlationId : null}
          onRetry={() => void query.refetch()}
        />
      ) : (
        <DataTable
          caption={challengeMessages.title}
          columns={[
            { id: "title", header: challengeMessages.columnTitle, cell: (row) => row.title },
            { id: "type", header: challengeMessages.columnType, cell: (row) => typeLabel(row.type) },
            {
              id: "state",
              header: challengeMessages.columnState,
              cell: (row) => {
                const state = stateBadge(row.state);
                return <StatusBadge tone={state.tone}>{state.label}</StatusBadge>;
              },
            },
            { id: "slug", header: challengeMessages.columnSlug, cell: (row) => row.slug },
            {
              id: "open",
              header: challengeMessages.open,
              cell: (row) => (
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => router.push(organizationHref(organization.slug, `/challenges/${row.id}`))}
                >
                  {challengeMessages.open} {row.title}
                </Button>
              ),
            },
          ]}
          rows={rows}
          rowKey={(row) => row.id}
          empty={
            <EmptyState
              title={challengeMessages.emptyTitle}
              description={challengeMessages.emptyDescription}
              action={
                canWrite ? (
                  <Link href={organizationHref(organization.slug, "/challenges/new")} className={buttonVariants()}>
                    {challengeMessages.emptyAction}
                  </Link>
                ) : null
              }
            />
          }
        />
      )}
    </div>
  );
}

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
import { formatDateTime } from "@/lib/dates";
import { assessmentMessages } from "@/lib/messages";
import { organizationHref } from "@/lib/navigation";
import { useStaffSession } from "@/lib/session";

type Assessment = { id: string; title: string; status: string; items: { id: string }[] };
type EventRow = { id: string; assessmentId: string; status: string; mode: string; windowStart: string; windowEnd: string };

function statusBadge(status: string) {
  if (status === "published" || status === "open") return { tone: "success" as const, label: status === "open" ? assessmentMessages.statusOpen : assessmentMessages.statusPublished };
  if (status === "cancelled") return { tone: "danger" as const, label: assessmentMessages.statusCancelled };
  if (status === "closed") return { tone: "warning" as const, label: assessmentMessages.statusClosed };
  return { tone: "neutral" as const, label: assessmentMessages.statusDraft };
}

export function EventsScreen() {
  const { organization, permissions } = useStaffSession();
  const router = useRouter();
  const canWrite = permissions.has("assessments.write");
  const templates = useQuery({
    queryKey: ["org", organization.slug, "assessments"],
    queryFn: () => api<{ data: Assessment[] }>("/api/v1/assessments"),
  });
  const events = useQuery({
    queryKey: ["org", organization.slug, "events"],
    queryFn: () => api<{ data: EventRow[] }>("/api/v1/events"),
  });

  return (
    <div className="grid gap-8">
      <PageHeader
        title={assessmentMessages.title}
        description={assessmentMessages.description}
        actions={
          canWrite ? (
            <Link href={organizationHref(organization.slug, "/events/templates/new")} className={buttonVariants()}>
              {assessmentMessages.createTemplate}
            </Link>
          ) : null
        }
      />
      <section className="grid gap-3" aria-labelledby="templates-heading">
        <h2 id="templates-heading" className="text-lg font-semibold">
          {assessmentMessages.templates}
        </h2>
        {templates.isPending ? (
          <div aria-busy="true">
            <Skeleton className="h-10" />
          </div>
        ) : templates.isError ? (
          <ErrorState
            message={templates.error instanceof ApiError ? templates.error.message : undefined}
            correlationId={templates.error instanceof ApiError ? templates.error.correlationId : null}
            onRetry={() => void templates.refetch()}
          />
        ) : (
          <DataTable
            caption={assessmentMessages.templates}
            columns={[
              { id: "title", header: assessmentMessages.columnTitle, cell: (row) => row.title },
              {
                id: "status",
                header: assessmentMessages.columnStatus,
                cell: (row) => {
                  const status = statusBadge(row.status);
                  return <StatusBadge tone={status.tone}>{status.label}</StatusBadge>;
                },
              },
              { id: "items", header: assessmentMessages.columnItems, cell: (row) => String(row.items.length) },
              {
                id: "open",
                header: assessmentMessages.open,
                cell: (row) => (
                  <Button size="sm" variant="secondary" onClick={() => router.push(organizationHref(organization.slug, `/events/templates/${row.id}`))}>
                    {assessmentMessages.open} {row.title}
                  </Button>
                ),
              },
            ]}
            rows={templates.data?.data ?? []}
            rowKey={(row) => row.id}
            empty={<EmptyState title={assessmentMessages.emptyTemplates} description={assessmentMessages.emptyTemplatesHint} />}
          />
        )}
      </section>
      <section className="grid gap-3" aria-labelledby="events-heading">
        <h2 id="events-heading" className="text-lg font-semibold">
          {assessmentMessages.events}
        </h2>
        {events.isPending ? (
          <div aria-busy="true">
            <Skeleton className="h-10" />
          </div>
        ) : events.isError ? (
          <ErrorState
            message={events.error instanceof ApiError ? events.error.message : undefined}
            correlationId={events.error instanceof ApiError ? events.error.correlationId : null}
            onRetry={() => void events.refetch()}
          />
        ) : (
          <DataTable
            caption={assessmentMessages.events}
            columns={[
              {
                id: "status",
                header: assessmentMessages.columnStatus,
                cell: (row) => {
                  const status = statusBadge(row.status);
                  return <StatusBadge tone={status.tone}>{status.label}</StatusBadge>;
                },
              },
              { id: "mode", header: assessmentMessages.columnMode, cell: (row) => (row.mode === "live" ? assessmentMessages.modeLive : assessmentMessages.modeAsync) },
              {
                id: "window",
                header: assessmentMessages.columnWindow,
                cell: (row) => `${formatDateTime(row.windowStart)} – ${formatDateTime(row.windowEnd)}`,
              },
              {
                id: "open",
                header: assessmentMessages.open,
                cell: (row) => (
                  <Button size="sm" variant="secondary" onClick={() => router.push(organizationHref(organization.slug, `/events/${row.id}`))}>
                    {assessmentMessages.open} {row.id.slice(0, 8)}
                  </Button>
                ),
              },
            ]}
            rows={events.data?.data ?? []}
            rowKey={(row) => row.id}
            empty={<EmptyState title={assessmentMessages.emptyEvents} description={assessmentMessages.emptyEventsHint} />}
          />
        )}
      </section>
    </div>
  );
}

"use client";

import { useQuery } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { PageHeader } from "@/components/page-header";
import { DataTable } from "@/components/ui/data-table";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/state";
import { StatusBadge } from "@/components/ui/status";
import { ApiError, api } from "@/lib/api";
import { formatDateTime } from "@/lib/dates";
import { reportMessages } from "@/lib/messages";
import { organizationHref } from "@/lib/navigation";
import { useStaffSession } from "@/lib/session";

type Assessment = { id: string; title: string };
type EventRow = { id: string; assessmentId: string; status: string; windowStart: string; windowEnd: string };

export function ReportsScreen() {
  const { organization } = useStaffSession();
  const router = useRouter();
  const events = useQuery({
    queryKey: ["org", organization.slug, "events"],
    queryFn: () => api<{ data: EventRow[] }>("/api/v1/events"),
  });
  const templates = useQuery({
    queryKey: ["org", organization.slug, "assessments"],
    queryFn: () => api<{ data: Assessment[] }>("/api/v1/assessments"),
  });
  const titles = new Map((templates.data?.data ?? []).map((row) => [row.id, row.title]));

  return (
    <div className="grid gap-6">
      <PageHeader title={reportMessages.title} description={reportMessages.description} />
      {events.isPending || templates.isPending ? (
        <div aria-busy="true">
          <Skeleton className="h-10" />
        </div>
      ) : events.isError || templates.isError ? (
        <ErrorState
          message={(events.error ?? templates.error) instanceof ApiError ? ((events.error ?? templates.error) as ApiError).message : undefined}
          correlationId={(events.error ?? templates.error) instanceof ApiError ? ((events.error ?? templates.error) as ApiError).correlationId : null}
          onRetry={() => {
            void events.refetch();
            void templates.refetch();
          }}
        />
      ) : (
        <DataTable
          caption={reportMessages.events}
          columns={[
            { id: "title", header: reportMessages.columnTitle, cell: (row) => titles.get(row.assessmentId) ?? row.assessmentId },
            {
              id: "status",
              header: reportMessages.columnStatus,
              cell: (row) => <StatusBadge tone={row.status === "open" ? "success" : "neutral"}>{row.status}</StatusBadge>,
            },
            {
              id: "window",
              header: reportMessages.columnWindow,
              cell: (row) => `${formatDateTime(row.windowStart)} – ${formatDateTime(row.windowEnd)}`,
            },
          ]}
          rows={events.data.data}
          rowKey={(row) => row.id}
          onRowActivate={(row) => router.push(organizationHref(organization.slug, `/reports/events/${row.id}`))}
          rowLabel={(row) => `${reportMessages.open} ${titles.get(row.assessmentId) ?? row.id}`}
          empty={<EmptyState title={reportMessages.emptyEvents} description={reportMessages.emptyEventsHint} />}
        />
      )}
    </div>
  );
}

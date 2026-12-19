"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { PageHeader } from "@/components/page-header";
import { DataTable } from "@/components/ui/data-table";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/state";
import { StatusBadge } from "@/components/ui/status";
import { ApiError, api } from "@/lib/api";
import { reportMessages } from "@/lib/messages";
import { organizationHref } from "@/lib/navigation";
import { useStaffSession } from "@/lib/session";

type AssignmentRow = {
  id: string;
  displayName: string | null;
  status: string;
  attemptId: string | null;
  attemptState: string | null;
};

export function EventAssignmentsScreen() {
  const params = useParams<{ eventId: string }>();
  const { organization, permissions } = useStaffSession();
  const router = useRouter();
  const canMonitor = permissions.has("assessments.monitor");
  const assignments = useQuery({
    queryKey: ["org", organization.slug, "events", params.eventId, "assignments"],
    queryFn: () => api<{ data: AssignmentRow[] }>(`/api/v1/events/${params.eventId}/assignments`),
    enabled: canMonitor,
  });

  if (!canMonitor) {
    return <ErrorState title={reportMessages.notFound} message={reportMessages.readOnly} />;
  }
  if (assignments.isPending) {
    return (
      <div aria-busy="true" className="grid gap-3">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-24" />
      </div>
    );
  }
  if (assignments.isError || !assignments.data) {
    return (
      <ErrorState
        title={reportMessages.notFound}
        message={assignments.error instanceof ApiError ? assignments.error.message : undefined}
        correlationId={assignments.error instanceof ApiError ? assignments.error.correlationId : null}
        onRetry={() => void assignments.refetch()}
      />
    );
  }

  return (
    <div className="grid gap-4">
      <PageHeader title={reportMessages.title} description={reportMessages.description} />
      <Link href={organizationHref(organization.slug, "/reports")} className="text-sm text-accent underline">
        {reportMessages.back}
      </Link>
      <DataTable
        caption={reportMessages.title}
        columns={[
          { id: "candidate", header: reportMessages.columnCandidate, cell: (row) => row.displayName || reportMessages.unnamed },
          { id: "status", header: reportMessages.columnStatus, cell: (row) => <StatusBadge>{row.status}</StatusBadge> },
          {
            id: "attempt",
            header: reportMessages.columnAttempt,
            cell: (row) => row.attemptState ?? reportMessages.noAttempt,
          },
        ]}
        rows={assignments.data.data}
        rowKey={(row) => row.id}
        onRowActivate={(row) => {
          if (row.attemptId) router.push(organizationHref(organization.slug, `/reports/${row.attemptId}`));
        }}
        rowLabel={(row) => `${reportMessages.open} ${row.displayName || reportMessages.unnamed}`}
        empty={<EmptyState title={reportMessages.emptyAssignments} description={reportMessages.emptyAssignmentsHint} />}
      />
    </div>
  );
}

"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { PageHeader } from "@/components/page-header";
import { ErrorState, Skeleton } from "@/components/ui/state";
import { StatusBadge } from "@/components/ui/status";
import { ApiError, api } from "@/lib/api";
import { formatDateTime } from "@/lib/dates";
import { assessmentMessages } from "@/lib/messages";
import { organizationHref } from "@/lib/navigation";
import { useStaffSession } from "@/lib/session";

type EventView = { id: string; assessmentId: string; status: string; mode: string; windowStart: string; windowEnd: string };

export function EventDetailScreen() {
  const params = useParams<{ eventId: string }>();
  const { organization } = useStaffSession();
  const event = useQuery({
    queryKey: ["org", organization.slug, "events", params.eventId],
    queryFn: () => api<EventView>(`/api/v1/events/${params.eventId}`),
  });

  if (event.isPending) {
    return (
      <div aria-busy="true" className="grid gap-3">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-24" />
      </div>
    );
  }
  if (event.isError || !event.data) {
    return (
      <ErrorState
        title={assessmentMessages.notFound}
        message={event.error instanceof ApiError ? event.error.message : undefined}
        correlationId={event.error instanceof ApiError ? event.error.correlationId : null}
        onRetry={() => void event.refetch()}
      />
    );
  }

  return (
    <div className="grid gap-4">
      <PageHeader
        title={assessmentMessages.events}
        description={`${formatDateTime(event.data.windowStart)} – ${formatDateTime(event.data.windowEnd)}`}
        actions={<StatusBadge tone={event.data.status === "open" ? "success" : "neutral"}>{event.data.status === "open" ? assessmentMessages.statusOpen : event.data.status}</StatusBadge>}
      />
      <Link href={organizationHref(organization.slug, "/events")} className="text-sm text-accent underline">
        {assessmentMessages.back}
      </Link>
      <p className="text-sm">
        {assessmentMessages.columnMode}: {event.data.mode === "live" ? assessmentMessages.modeLive : assessmentMessages.modeAsync}
      </p>
    </div>
  );
}

"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { ErrorState, Skeleton } from "@/components/ui/state";
import { Callout, StatusBadge } from "@/components/ui/status";
import { notify } from "@/components/ui/toast";
import { ApiError, api } from "@/lib/api";
import { formatDateTime } from "@/lib/dates";
import { assessmentMessages } from "@/lib/messages";
import { organizationHref } from "@/lib/navigation";
import { useStaffSession } from "@/lib/session";

type EventView = { id: string; assessmentId: string; status: string; mode: string; windowStart: string; windowEnd: string };

const inviteSchema = z.object({
  email: z.string().trim().email(assessmentMessages.required),
  displayName: z.string().trim().max(200),
});

export function EventDetailScreen() {
  const params = useParams<{ eventId: string }>();
  const { organization, permissions } = useStaffSession();
  const queryClient = useQueryClient();
  const canInvite = permissions.has("assessments.invite");
  const canSchedule = permissions.has("assessments.schedule");
  const eventKey = ["org", organization.slug, "events", params.eventId] as const;
  const event = useQuery({
    queryKey: eventKey,
    queryFn: () => api<EventView>(`/api/v1/events/${params.eventId}`),
  });
  const inviteForm = useForm<z.infer<typeof inviteSchema>>({
    resolver: zodResolver(inviteSchema),
    defaultValues: { email: "", displayName: "" },
  });
  const invite = useMutation({
    mutationFn: (values: z.infer<typeof inviteSchema>) =>
      api("/api/v1/invitations", {
        method: "POST",
        body: JSON.stringify({
          eventId: params.eventId,
          email: values.email,
          displayName: values.displayName || undefined,
        }),
      }),
    onSuccess: () => {
      notify.success(assessmentMessages.invited);
      inviteForm.reset({ email: "", displayName: "" });
    },
    onError: (error) => notify.error(error),
  });
  const close = useMutation({
    mutationFn: () => api<EventView>(`/api/v1/events/${params.eventId}:close`, { method: "POST" }),
    onSuccess: async (updated) => {
      queryClient.setQueryData(eventKey, updated);
      notify.success(assessmentMessages.closed);
    },
    onError: (error) => notify.error(error),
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
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge tone={event.data.status === "open" ? "success" : event.data.status === "closed" ? "warning" : "neutral"}>
              {event.data.status === "open" ? assessmentMessages.statusOpen : event.data.status === "closed" ? assessmentMessages.statusClosed : event.data.status}
            </StatusBadge>
            {canSchedule && event.data.status === "open" ? (
              <ConfirmDialog
                trigger={<Button variant="secondary">{assessmentMessages.close}</Button>}
                title={assessmentMessages.closeTitle}
                description={assessmentMessages.closeDescription}
                confirmLabel={assessmentMessages.closeTitle}
                onConfirm={() => close.mutateAsync()}
              />
            ) : null}
          </div>
        }
      />
      <Link href={organizationHref(organization.slug, "/events")} className="text-sm text-accent underline">
        {assessmentMessages.back}
      </Link>
      <p className="text-sm">
        {assessmentMessages.columnMode}: {event.data.mode === "live" ? assessmentMessages.modeLive : assessmentMessages.modeAsync}
      </p>
      {canInvite && event.data.status === "open" ? (
        <Card>
          <CardHeader title={assessmentMessages.inviteTitle} description={assessmentMessages.inviteDescription} />
          <CardBody>
            <form className="grid max-w-xl gap-4" onSubmit={inviteForm.handleSubmit((values) => invite.mutate(values))} noValidate>
              <Field label={assessmentMessages.inviteEmail} error={inviteForm.formState.errors.email?.message}>
                <Input type="email" autoComplete="email" {...inviteForm.register("email")} />
              </Field>
              <Field label={assessmentMessages.inviteName} hint={assessmentMessages.inviteNameHint} error={inviteForm.formState.errors.displayName?.message}>
                <Input autoComplete="name" {...inviteForm.register("displayName")} />
              </Field>
              <Button type="submit" pending={invite.isPending}>
                {assessmentMessages.invite}
              </Button>
            </form>
            {invite.isSuccess ? <Callout tone="success" title={assessmentMessages.invited} className="mt-4">{assessmentMessages.inviteHint}</Callout> : null}
          </CardBody>
        </Card>
      ) : null}
    </div>
  );
}

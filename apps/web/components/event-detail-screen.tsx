"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Checkbox, Input, Textarea } from "@/components/ui/input";
import { DataTable } from "@/components/ui/data-table";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/state";
import { Callout, StatusBadge } from "@/components/ui/status";
import { notify } from "@/components/ui/toast";
import { ApiError, api } from "@/lib/api";
import { formatDateTime } from "@/lib/dates";
import { assessmentMessages } from "@/lib/messages";
import { organizationHref } from "@/lib/navigation";
import { useStaffSession } from "@/lib/session";

type EventView = { id: string; assessmentId: string; status: string; mode: string; windowStart: string; windowEnd: string };
type AssignmentRow = {
  id: string;
  displayName: string | null;
  status: string;
  accommodationSeconds: number;
  attemptId: string | null;
  attemptState: string | null;
};
type BatchResult = { email: string; status: string; detail?: string; token?: string };

const inviteSchema = z.object({
  email: z.string().trim().email(assessmentMessages.required),
  displayName: z.string().trim().max(200),
  accommodationSeconds: z
    .string()
    .trim()
    .refine((value) => value === "" || (/^\d+$/.test(value) && Number(value) <= 86400), assessmentMessages.required),
});

const windowSchema = z.object({
  windowStart: z.string().min(1, assessmentMessages.required),
  windowEnd: z.string().min(1, assessmentMessages.required),
});

function localValue(iso: string) {
  const date = new Date(iso);
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function parseBatch(text: string) {
  return text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => {
      const [email, ...rest] = line.split(",");
      return { email: email.trim(), displayName: rest.join(",").trim() || undefined };
    });
}

export function EventDetailScreen() {
  const params = useParams<{ eventId: string }>();
  const { organization, permissions } = useStaffSession();
  const queryClient = useQueryClient();
  const canInvite = permissions.has("assessments.invite");
  const canSchedule = permissions.has("assessments.schedule");
  const canMonitor = permissions.has("assessments.monitor");
  const eventKey = ["org", organization.slug, "events", params.eventId] as const;
  const assignmentsKey = ["org", organization.slug, "events", params.eventId, "assignments"] as const;
  const [batchText, setBatchText] = useState("");
  const [batchResults, setBatchResults] = useState<BatchResult[]>([]);
  const [cancelInProgress, setCancelInProgress] = useState(false);
  const [accommodationDrafts, setAccommodationDrafts] = useState<Record<string, string>>({});
  const event = useQuery({
    queryKey: eventKey,
    queryFn: () => api<EventView>(`/api/v1/events/${params.eventId}`),
  });
  const assignments = useQuery({
    queryKey: assignmentsKey,
    queryFn: () => api<{ data: AssignmentRow[] }>(`/api/v1/events/${params.eventId}/assignments`),
    enabled: canMonitor,
  });
  const inviteForm = useForm<z.infer<typeof inviteSchema>>({
    resolver: zodResolver(inviteSchema),
    defaultValues: { email: "", displayName: "", accommodationSeconds: "" },
  });
  const windowForm = useForm<z.infer<typeof windowSchema>>({
    resolver: zodResolver(windowSchema),
    values: event.data
      ? { windowStart: localValue(event.data.windowStart), windowEnd: localValue(event.data.windowEnd) }
      : { windowStart: "", windowEnd: "" },
  });
  const invite = useMutation({
    mutationFn: (values: z.infer<typeof inviteSchema>) =>
      api("/api/v1/invitations", {
        method: "POST",
        body: JSON.stringify({
          eventId: params.eventId,
          email: values.email,
          displayName: values.displayName || undefined,
          accommodationSeconds: values.accommodationSeconds === "" ? 0 : Number(values.accommodationSeconds),
        }),
      }),
    onSuccess: async () => {
      notify.success(assessmentMessages.invited);
      inviteForm.reset({ email: "", displayName: "", accommodationSeconds: "" });
      await queryClient.invalidateQueries({ queryKey: assignmentsKey });
    },
    onError: (error) => notify.error(error),
  });
  const batch = useMutation({
    mutationFn: () =>
      api<{ results: BatchResult[] }>("/api/v1/invitations:batch", {
        method: "POST",
        body: JSON.stringify({ eventId: params.eventId, rows: parseBatch(batchText) }),
      }),
    onSuccess: async (body) => {
      setBatchResults(body.results.map(({ token: _token, ...row }) => row));
      setBatchText("");
      notify.success(assessmentMessages.batchDone);
      await queryClient.invalidateQueries({ queryKey: assignmentsKey });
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
  const cancel = useMutation({
    mutationFn: () =>
      api<EventView>(`/api/v1/events/${params.eventId}:cancel`, {
        method: "POST",
        body: JSON.stringify({ cancelInProgress }),
      }),
    onSuccess: async (updated) => {
      queryClient.setQueryData(eventKey, updated);
      notify.success(assessmentMessages.cancelled);
    },
    onError: (error) => notify.error(error),
  });
  const reschedule = useMutation({
    mutationFn: (values: z.infer<typeof windowSchema>) =>
      api<EventView>(`/api/v1/events/${params.eventId}:reschedule`, {
        method: "POST",
        body: JSON.stringify({
          windowStart: new Date(values.windowStart).toISOString(),
          windowEnd: new Date(values.windowEnd).toISOString(),
        }),
      }),
    onSuccess: async (updated) => {
      queryClient.setQueryData(eventKey, updated);
      notify.success(assessmentMessages.rescheduled);
    },
    onError: (error) => notify.error(error),
  });
  const accommodation = useMutation({
    mutationFn: ({ assignmentId, seconds }: { assignmentId: string; seconds: number }) =>
      api(`/api/v1/assignments/${assignmentId}`, {
        method: "PATCH",
        body: JSON.stringify({ accommodationSeconds: seconds }),
      }),
    onSuccess: async () => {
      notify.success(assessmentMessages.accommodationSaved);
      await queryClient.invalidateQueries({ queryKey: assignmentsKey });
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

  const open = event.data.status === "open";
  const canChangeWindow = canSchedule && event.data.status !== "closed" && event.data.status !== "cancelled";

  return (
    <div className="grid gap-4">
      <PageHeader
        title={assessmentMessages.events}
        description={`${formatDateTime(event.data.windowStart)} – ${formatDateTime(event.data.windowEnd)}`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge
              tone={
                event.data.status === "open"
                  ? "success"
                  : event.data.status === "closed"
                    ? "warning"
                    : event.data.status === "cancelled"
                      ? "danger"
                      : "neutral"
              }
            >
              {event.data.status === "open"
                ? assessmentMessages.statusOpen
                : event.data.status === "closed"
                  ? assessmentMessages.statusClosed
                  : event.data.status === "cancelled"
                    ? assessmentMessages.statusCancelled
                    : event.data.status}
            </StatusBadge>
            {canSchedule && open ? (
              <ConfirmDialog
                trigger={<Button variant="secondary">{assessmentMessages.close}</Button>}
                title={assessmentMessages.closeTitle}
                description={assessmentMessages.closeDescription}
                confirmLabel={assessmentMessages.closeTitle}
                onConfirm={() => close.mutateAsync()}
              />
            ) : null}
            {canSchedule && event.data.status !== "cancelled" && event.data.status !== "closed" ? (
              <ConfirmDialog
                trigger={<Button variant="danger">{assessmentMessages.cancel}</Button>}
                title={assessmentMessages.cancelTitle}
                description={
                  <span className="grid gap-3">
                    <span>{assessmentMessages.cancelDescription}</span>
                    <label className="flex items-center gap-2 text-sm">
                      <Checkbox checked={cancelInProgress} onChange={(change) => setCancelInProgress(change.target.checked)} />
                      {assessmentMessages.cancelInProgress}
                    </label>
                  </span>
                }
                confirmLabel={assessmentMessages.cancelTitle}
                tone="danger"
                onConfirm={() => cancel.mutateAsync()}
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
      {canChangeWindow ? (
        <Card>
          <CardHeader title={assessmentMessages.rescheduleTitle} />
          <CardBody>
            <form className="grid max-w-xl gap-4" onSubmit={windowForm.handleSubmit((values) => reschedule.mutate(values))} noValidate>
              <Field label={assessmentMessages.windowStart} error={windowForm.formState.errors.windowStart?.message}>
                <Input type="datetime-local" {...windowForm.register("windowStart")} />
              </Field>
              <Field label={assessmentMessages.windowEnd} error={windowForm.formState.errors.windowEnd?.message}>
                <Input type="datetime-local" {...windowForm.register("windowEnd")} />
              </Field>
              <Button type="submit" pending={reschedule.isPending}>
                {assessmentMessages.reschedule}
              </Button>
            </form>
          </CardBody>
        </Card>
      ) : null}
      {canInvite && open ? (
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
              <Field
                label={assessmentMessages.inviteAccommodation}
                hint={assessmentMessages.inviteAccommodationHint}
                error={inviteForm.formState.errors.accommodationSeconds?.message}
              >
                <Input inputMode="numeric" {...inviteForm.register("accommodationSeconds")} />
              </Field>
              <Button type="submit" pending={invite.isPending}>
                {assessmentMessages.invite}
              </Button>
            </form>
            {invite.isSuccess ? <Callout tone="success" title={assessmentMessages.invited} className="mt-4">{assessmentMessages.inviteHint}</Callout> : null}
          </CardBody>
        </Card>
      ) : null}
      {canInvite && open ? (
        <Card>
          <CardHeader title={assessmentMessages.batchTitle} description={assessmentMessages.batchDescription} />
          <CardBody>
            <form
              className="grid max-w-xl gap-4"
              onSubmit={(submit) => {
                submit.preventDefault();
                if (parseBatch(batchText).length === 0) return;
                batch.mutate();
              }}
            >
              <Field label={assessmentMessages.batchRows}>
                <Textarea value={batchText} onChange={(change) => setBatchText(change.target.value)} />
              </Field>
              <Button type="submit" pending={batch.isPending}>
                {assessmentMessages.batchInvite}
              </Button>
            </form>
            {batchResults.length > 0 ? (
              <ul className="mt-4 grid gap-1 text-sm">
                {batchResults.map((row) => (
                  <li key={`${row.email}-${row.status}`}>
                    {row.email}: {row.status === "invited" ? assessmentMessages.batchInvited : `${assessmentMessages.batchFailed}${row.detail ? ` — ${row.detail}` : ""}`}
                  </li>
                ))}
              </ul>
            ) : null}
          </CardBody>
        </Card>
      ) : null}
      {canMonitor ? (
        assignments.isPending ? (
          <div aria-busy="true">
            <Skeleton className="h-24" />
          </div>
        ) : assignments.isError || !assignments.data ? (
          <ErrorState
            title={assessmentMessages.notFound}
            message={assignments.error instanceof ApiError ? assignments.error.message : undefined}
            correlationId={assignments.error instanceof ApiError ? assignments.error.correlationId : null}
            onRetry={() => void assignments.refetch()}
          />
        ) : (
          <DataTable
            caption={assessmentMessages.assignments}
            columns={[
              { id: "name", header: assessmentMessages.columnCandidate, cell: (row) => row.displayName || assessmentMessages.columnCandidate },
              { id: "status", header: assessmentMessages.columnStatus, cell: (row) => <StatusBadge>{row.status}</StatusBadge> },
              { id: "attempt", header: assessmentMessages.columnAttempt, cell: (row) => row.attemptState || assessmentMessages.noAttempt },
              {
                id: "accommodation",
                header: assessmentMessages.columnAccommodation,
                cell: (row) =>
                  canInvite ? (
                    <form
                      className="flex flex-wrap items-center gap-2"
                      onSubmit={(submit) => {
                        submit.preventDefault();
                        const raw = accommodationDrafts[row.id] ?? String(row.accommodationSeconds);
                        if (!/^\d+$/.test(raw) || Number(raw) > 86400) return;
                        accommodation.mutate({ assignmentId: row.id, seconds: Number(raw) });
                      }}
                    >
                      <Input
                        aria-label={`${assessmentMessages.columnAccommodation} ${row.displayName || row.id}`}
                        className="w-24"
                        inputMode="numeric"
                        value={accommodationDrafts[row.id] ?? String(row.accommodationSeconds)}
                        onChange={(change) => setAccommodationDrafts((current) => ({ ...current, [row.id]: change.target.value }))}
                      />
                      <Button type="submit" size="sm" variant="secondary" pending={accommodation.isPending}>
                        {assessmentMessages.saveAccommodation}
                      </Button>
                    </form>
                  ) : (
                    String(row.accommodationSeconds)
                  ),
              },
            ]}
            rows={assignments.data.data}
            rowKey={(row) => row.id}
            empty={<EmptyState title={assessmentMessages.assignmentsEmpty} description={assessmentMessages.assignmentsEmptyHint} />}
          />
        )
      ) : null}
    </div>
  );
}

"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { ErrorState, Skeleton } from "@/components/ui/state";
import { Callout, StatusBadge } from "@/components/ui/status";
import { notify } from "@/components/ui/toast";
import { ApiError, api } from "@/lib/api";
import { assessmentMessages } from "@/lib/messages";
import { organizationHref } from "@/lib/navigation";
import { useStaffSession } from "@/lib/session";

type Assessment = {
  id: string;
  title: string;
  status: string;
  durationSeconds: number;
  items: { id: string; challengeVersionId: string; weight: string; position: number }[];
  warnings: { code: string }[];
};

type ChallengeRow = { id: string; title: string; state: string; versionId: string };
type Completion = {
  submitted: number;
  expired: number;
  cancelled: number;
  inProgress: number;
  durationSeconds: { count: number; average: number | null };
  scoreDistribution: { scoreTotal: number; count: number }[];
};

const itemSchema = z.object({
  challengeVersionId: z.string().min(1, assessmentMessages.required),
  weight: z.string().refine((value) => Number(value) > 0, assessmentMessages.required),
});

const windowSchema = z.object({
  windowStart: z.string().min(1, assessmentMessages.required),
  windowEnd: z.string().min(1, assessmentMessages.required),
});

function localValue(date: Date) {
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export function TemplateEditorScreen() {
  const params = useParams<{ assessmentId: string }>();
  const assessmentId = params.assessmentId;
  const { organization, permissions } = useStaffSession();
  const router = useRouter();
  const queryClient = useQueryClient();
  const canWrite = permissions.has("assessments.write");
  const canSchedule = permissions.has("assessments.schedule");
  const canMonitor = permissions.has("assessments.monitor");

  const assessment = useQuery({
    queryKey: ["org", organization.slug, "assessments", assessmentId],
    queryFn: () => api<Assessment>(`/api/v1/assessments/${assessmentId}`),
  });
  const challenges = useQuery({
    queryKey: ["org", organization.slug, "challenges"],
    queryFn: () => api<{ data: ChallengeRow[] }>("/api/v1/challenges"),
    enabled: canWrite,
  });
  const completion = useQuery({
    queryKey: ["org", organization.slug, "assessments", assessmentId, "completion"],
    queryFn: () => api<Completion>(`/api/v1/assessments/${assessmentId}/completion`),
    enabled: canMonitor,
  });

  const itemForm = useForm<z.infer<typeof itemSchema>>({
    resolver: zodResolver(itemSchema),
    defaultValues: { challengeVersionId: "", weight: "1" },
  });
  const windowForm = useForm<z.infer<typeof windowSchema>>({
    resolver: zodResolver(windowSchema),
    defaultValues: {
      windowStart: localValue(new Date(Date.now() - 5 * 60 * 1000)),
      windowEnd: localValue(new Date(Date.now() + 2 * 60 * 60 * 1000)),
    },
  });

  const addItem = useMutation({
    mutationFn: (values: z.infer<typeof itemSchema>) =>
      api(`/api/v1/assessments/${assessmentId}/items`, {
        method: "POST",
        body: JSON.stringify({ challengeVersionId: values.challengeVersionId, weight: Number(values.weight) }),
      }),
    onSuccess: async () => {
      notify.success(assessmentMessages.itemAdded);
      itemForm.reset({ challengeVersionId: "", weight: "1" });
      await queryClient.invalidateQueries({ queryKey: ["org", organization.slug] });
    },
    onError: (error) => notify.error(error),
  });

  const schedule = useMutation({
    mutationFn: (values: z.infer<typeof windowSchema>) =>
      api<{ eventId: string }>("/api/v1/events", {
        method: "POST",
        body: JSON.stringify({
          assessmentId,
          durationSeconds: assessment.data?.durationSeconds ?? 3600,
          windowStart: new Date(values.windowStart).toISOString(),
          windowEnd: new Date(values.windowEnd).toISOString(),
        }),
      }),
    onSuccess: async (created) => {
      notify.success(assessmentMessages.scheduled);
      await queryClient.invalidateQueries({ queryKey: ["org", organization.slug] });
      router.push(organizationHref(organization.slug, `/events/${created.eventId}`));
    },
    onError: (error) => notify.error(error),
  });

  if (assessment.isPending) {
    return (
      <div aria-busy="true" className="grid gap-3">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-40" />
      </div>
    );
  }
  if (assessment.isError || !assessment.data) {
    return (
      <ErrorState
        title={assessmentMessages.notFound}
        message={assessment.error instanceof ApiError ? assessment.error.message : undefined}
        correlationId={assessment.error instanceof ApiError ? assessment.error.correlationId : null}
        onRetry={() => void assessment.refetch()}
      />
    );
  }

  const published = (challenges.data?.data ?? []).filter((row) => row.state === "published");
  const draft = assessment.data.status === "draft";

  return (
    <div className="grid gap-6">
      <PageHeader
        title={assessment.data.title}
        description={`${assessment.data.items.length} items`}
        actions={<StatusBadge tone={assessment.data.status === "published" ? "success" : "neutral"}>{assessment.data.status === "published" ? assessmentMessages.statusPublished : assessmentMessages.statusDraft}</StatusBadge>}
      />
      <Link href={organizationHref(organization.slug, "/events")} className="text-sm text-accent underline">
        {assessmentMessages.back}
      </Link>
      {!canWrite ? <Callout title={assessmentMessages.readOnly} /> : null}
      {assessment.data.warnings.length > 0 ? <Callout tone="warning" title="Prerequisite warning" /> : null}
      <Card>
        <CardHeader title={assessmentMessages.columnItems} />
        <CardBody>
          {assessment.data.items.length === 0 ? (
            <p className="text-sm text-muted">{assessmentMessages.needItems}</p>
          ) : (
            <ol className="grid gap-2">
              {assessment.data.items.map((item) => (
                <li key={item.id} className="rounded-md border border-border px-3 py-2 text-sm">
                  {item.position}. {item.challengeVersionId} · weight {item.weight}
                </li>
              ))}
            </ol>
          )}
        </CardBody>
      </Card>
      {canWrite && draft ? (
        <Card>
          <CardHeader title={assessmentMessages.addItem} />
          <CardBody>
            <form className="grid max-w-xl gap-4" onSubmit={itemForm.handleSubmit((values) => addItem.mutate(values))} noValidate>
              <Field label={assessmentMessages.publishedVersion} error={itemForm.formState.errors.challengeVersionId?.message}>
                <Select {...itemForm.register("challengeVersionId")}>
                  <option value="">Select a published version</option>
                  {published.map((row) => (
                    <option key={row.versionId} value={row.versionId}>
                      {row.title}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label={assessmentMessages.weight} error={itemForm.formState.errors.weight?.message}>
                <Input type="number" min={0.1} step="0.1" {...itemForm.register("weight")} />
              </Field>
              <Button type="submit" pending={addItem.isPending}>
                {assessmentMessages.addItem}
              </Button>
            </form>
          </CardBody>
        </Card>
      ) : null}
      {canMonitor ? (
        completion.isPending ? (
          <div aria-busy="true">
            <Skeleton className="h-24" />
          </div>
        ) : completion.isError || !completion.data ? (
          <ErrorState
            title={assessmentMessages.notFound}
            message={completion.error instanceof ApiError ? completion.error.message : undefined}
            correlationId={completion.error instanceof ApiError ? completion.error.correlationId : null}
            onRetry={() => void completion.refetch()}
          />
        ) : (
          <Card>
            <CardHeader title={assessmentMessages.completion} description={assessmentMessages.completionHint} />
            <CardBody>
              <dl className="grid gap-2 text-sm sm:grid-cols-2">
                <div>
                  <dt className="text-muted">{assessmentMessages.submitted}</dt>
                  <dd>{completion.data.submitted}</dd>
                </div>
                <div>
                  <dt className="text-muted">{assessmentMessages.expired}</dt>
                  <dd>{completion.data.expired}</dd>
                </div>
                <div>
                  <dt className="text-muted">{assessmentMessages.cancelledAttempts}</dt>
                  <dd>{completion.data.cancelled}</dd>
                </div>
                <div>
                  <dt className="text-muted">{assessmentMessages.inProgress}</dt>
                  <dd>{completion.data.inProgress}</dd>
                </div>
                <div>
                  <dt className="text-muted">{assessmentMessages.averageDuration}</dt>
                  <dd>{completion.data.durationSeconds.average === null ? "—" : `${Math.round(completion.data.durationSeconds.average)} s`}</dd>
                </div>
              </dl>
              <p className="mt-4 text-sm font-medium">{assessmentMessages.scoreDistribution}</p>
              {completion.data.scoreDistribution.length === 0 ? (
                <p className="text-sm text-muted">{assessmentMessages.noScores}</p>
              ) : (
                <ul className="mt-2 grid gap-1 text-sm">
                  {completion.data.scoreDistribution.map((row) => (
                    <li key={row.scoreTotal}>
                      {row.scoreTotal}: {row.count}
                    </li>
                  ))}
                </ul>
              )}
            </CardBody>
          </Card>
        )
      ) : null}
      {canSchedule && assessment.data.items.length > 0 ? (
        <Card>
          <CardHeader title={assessmentMessages.scheduleTitle} />
          <CardBody>
            <form className="grid max-w-xl gap-4" onSubmit={windowForm.handleSubmit((values) => schedule.mutate(values))} noValidate>
              <Field label={assessmentMessages.windowStart} error={windowForm.formState.errors.windowStart?.message}>
                <Input type="datetime-local" {...windowForm.register("windowStart")} />
              </Field>
              <Field label={assessmentMessages.windowEnd} error={windowForm.formState.errors.windowEnd?.message}>
                <Input type="datetime-local" {...windowForm.register("windowEnd")} />
              </Field>
              <Button type="submit" pending={schedule.isPending}>
                {assessmentMessages.schedule}
              </Button>
            </form>
          </CardBody>
        </Card>
      ) : null}
    </div>
  );
}

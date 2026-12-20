"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Checkbox, Input, Select, Textarea } from "@/components/ui/input";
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
  passingThresholdPercent: string | null;
  randomizeOrder: boolean;
  toolsPolicy: string;
  documentationPolicy: string;
  version: number;
  items: { id: string; challengeVersionId: string; weight: string; position: number; mandatory: boolean }[];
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
  mandatory: z.boolean(),
});

const windowSchema = z.object({
  windowStart: z.string().min(1, assessmentMessages.required),
  windowEnd: z.string().min(1, assessmentMessages.required),
  mode: z.enum(["asynchronous", "live"]),
});

const detailsSchema = z.object({
  title: z.string().trim().min(1, assessmentMessages.required).max(200),
  durationSeconds: z.string().refine((value) => {
    const parsed = Number(value);
    return Number.isInteger(parsed) && parsed >= 60 && parsed <= 86400;
  }, assessmentMessages.durationRange),
  passingThresholdPercent: z
    .string()
    .trim()
    .refine((value) => value === "" || (!Number.isNaN(Number(value)) && Number(value) >= 0 && Number(value) <= 100), assessmentMessages.thresholdRange),
  randomizeOrder: z.boolean(),
  toolsPolicy: z.string().max(4000),
  documentationPolicy: z.string().max(4000),
});

type DetailsValues = z.infer<typeof detailsSchema>;

function localValue(date: Date) {
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function toDetails(assessment: Assessment): DetailsValues {
  return {
    title: assessment.title,
    durationSeconds: String(assessment.durationSeconds),
    passingThresholdPercent: assessment.passingThresholdPercent ?? "",
    randomizeOrder: assessment.randomizeOrder,
    toolsPolicy: assessment.toolsPolicy,
    documentationPolicy: assessment.documentationPolicy,
  };
}

function thresholdLabel(value: string | null) {
  return value === null ? assessmentMessages.unsetThreshold : value;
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

  const detailsForm = useForm<DetailsValues>({
    resolver: zodResolver(detailsSchema),
    defaultValues: {
      title: "",
      durationSeconds: "3600",
      passingThresholdPercent: "",
      randomizeOrder: false,
      toolsPolicy: "",
      documentationPolicy: "",
    },
  });
  const itemForm = useForm<z.infer<typeof itemSchema>>({
    resolver: zodResolver(itemSchema),
    defaultValues: { challengeVersionId: "", weight: "1", mandatory: true },
  });
  const windowForm = useForm<z.infer<typeof windowSchema>>({
    resolver: zodResolver(windowSchema),
    defaultValues: {
      windowStart: localValue(new Date(Date.now() - 5 * 60 * 1000)),
      windowEnd: localValue(new Date(Date.now() + 2 * 60 * 60 * 1000)),
      mode: "asynchronous",
    },
  });

  useEffect(() => {
    if (assessment.data) detailsForm.reset(toDetails(assessment.data));
  }, [assessment.data, detailsForm]);

  const saveDetails = useMutation({
    mutationFn: (values: DetailsValues) => {
      if (!assessment.data) throw new Error("assessment is not loaded");
      return api<Assessment>(`/api/v1/assessments/${assessmentId}`, {
        method: "PATCH",
        body: JSON.stringify({
          version: assessment.data.version,
          title: values.title,
          durationSeconds: Number(values.durationSeconds),
          passingThresholdPercent: values.passingThresholdPercent === "" ? null : Number(values.passingThresholdPercent),
          randomizeOrder: values.randomizeOrder,
          toolsPolicy: values.toolsPolicy,
          documentationPolicy: values.documentationPolicy,
        }),
      });
    },
    onSuccess: async (updated) => {
      queryClient.setQueryData(["org", organization.slug, "assessments", assessmentId], updated);
      detailsForm.reset(toDetails(updated));
      notify.success(assessmentMessages.saved);
      await queryClient.invalidateQueries({ queryKey: ["org", organization.slug, "assessments"] });
    },
    onError: async (error) => {
      if (error instanceof ApiError && error.status === 409) {
        notify.error(new Error(assessmentMessages.conflict));
        await assessment.refetch();
        return;
      }
      notify.error(error);
    },
  });

  const addItem = useMutation({
    mutationFn: (values: z.infer<typeof itemSchema>) =>
      api(`/api/v1/assessments/${assessmentId}/items`, {
        method: "POST",
        body: JSON.stringify({
          challengeVersionId: values.challengeVersionId,
          weight: Number(values.weight),
          mandatory: values.mandatory,
        }),
      }),
    onSuccess: async () => {
      notify.success(assessmentMessages.itemAdded);
      itemForm.reset({ challengeVersionId: "", weight: "1", mandatory: true });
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
          mode: values.mode,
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
        <CardHeader title={assessmentMessages.details} />
        <CardBody>
          <dl className="grid gap-2 text-sm sm:grid-cols-2">
            <div>
              <dt className="text-muted">{assessmentMessages.templateTitle}</dt>
              <dd>{assessment.data.title}</dd>
            </div>
            <div>
              <dt className="text-muted">{assessmentMessages.duration}</dt>
              <dd>{assessment.data.durationSeconds}</dd>
            </div>
            <div>
              <dt className="text-muted">{assessmentMessages.passThreshold}</dt>
              <dd>{thresholdLabel(assessment.data.passingThresholdPercent)}</dd>
            </div>
            <div>
              <dt className="text-muted">{assessmentMessages.randomize}</dt>
              <dd>{assessment.data.randomizeOrder ? assessmentMessages.randomizeOn : assessmentMessages.randomizeOff}</dd>
            </div>
            <div className="sm:col-span-2">
              <dt className="text-muted">{assessmentMessages.toolsPolicy}</dt>
              <dd>{assessment.data.toolsPolicy || "—"}</dd>
            </div>
            <div className="sm:col-span-2">
              <dt className="text-muted">{assessmentMessages.documentationPolicy}</dt>
              <dd>{assessment.data.documentationPolicy || "—"}</dd>
            </div>
          </dl>
        </CardBody>
      </Card>
      {canWrite && draft ? (
        <Card>
          <CardHeader title={assessmentMessages.save} />
          <CardBody>
            <form className="grid max-w-xl gap-4" onSubmit={detailsForm.handleSubmit((values) => saveDetails.mutate(values))} noValidate>
              <Field label={assessmentMessages.templateTitle} error={detailsForm.formState.errors.title?.message}>
                <Input {...detailsForm.register("title")} />
              </Field>
              <Field label={assessmentMessages.duration} error={detailsForm.formState.errors.durationSeconds?.message}>
                <Input type="number" min={60} max={86400} {...detailsForm.register("durationSeconds")} />
              </Field>
              <Field
                label={assessmentMessages.passThreshold}
                hint={assessmentMessages.passThresholdHint}
                error={detailsForm.formState.errors.passingThresholdPercent?.message}
              >
                <Input type="number" min={0} max={100} step="0.01" {...detailsForm.register("passingThresholdPercent")} />
              </Field>
              <label className="flex items-center gap-2 text-sm">
                <Checkbox {...detailsForm.register("randomizeOrder")} />
                {assessmentMessages.randomize}
              </label>
              <Field label={assessmentMessages.toolsPolicy} error={detailsForm.formState.errors.toolsPolicy?.message}>
                <Textarea {...detailsForm.register("toolsPolicy")} />
              </Field>
              <Field label={assessmentMessages.documentationPolicy} error={detailsForm.formState.errors.documentationPolicy?.message}>
                <Textarea {...detailsForm.register("documentationPolicy")} />
              </Field>
              <Button type="submit" pending={saveDetails.isPending}>
                {assessmentMessages.save}
              </Button>
            </form>
          </CardBody>
        </Card>
      ) : null}
      <Card>
        <CardHeader title={assessmentMessages.columnItems} />
        <CardBody>
          {assessment.data.items.length === 0 ? (
            <p className="text-sm text-muted">{assessmentMessages.needItems}</p>
          ) : (
            <ol className="grid gap-2">
              {assessment.data.items.map((item) => (
                <li key={item.id} className="rounded-md border border-border px-3 py-2 text-sm">
                  {item.position}. {item.challengeVersionId} · weight {item.weight} ·{" "}
                  {item.mandatory ? assessmentMessages.mandatory : assessmentMessages.optional}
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
              <label className="flex items-center gap-2 text-sm">
                <Checkbox {...itemForm.register("mandatory")} />
                {assessmentMessages.mandatoryFlag}
              </label>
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
              <Field label={assessmentMessages.columnMode} hint={assessmentMessages.modeHint} error={windowForm.formState.errors.mode?.message}>
                <Select {...windowForm.register("mode")}>
                  <option value="asynchronous">{assessmentMessages.modeAsync}</option>
                  <option value="live">{assessmentMessages.modeLive}</option>
                </Select>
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

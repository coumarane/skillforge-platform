"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useFieldArray, useForm } from "react-hook-form";
import { z } from "zod";
import { Markdown } from "@/components/markdown";
import { PageHeader } from "@/components/page-header";
import { RubricFields, RubricSummary } from "@/components/rubric-fields";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Checkbox, Input, Select, Textarea } from "@/components/ui/input";
import { ErrorState, Skeleton } from "@/components/ui/state";
import { Callout, StatusBadge } from "@/components/ui/status";
import { notify } from "@/components/ui/toast";
import { ApiError, api } from "@/lib/api";
import { DIFFICULTIES, joinList, splitList } from "@/lib/challenge-metadata";
import { challengeMessages } from "@/lib/messages";
import { organizationHref } from "@/lib/navigation";
import { DEFAULT_RUBRIC, isRubricType, rubricFromStored, rubricPayload, rubricRowsValid, type StoredCriterion } from "@/lib/rubric";
import { useStaffSession } from "@/lib/session";

type ChallengeDetail = {
  id: string;
  slug: string;
  versions: { id: string; versionNumber: number; state: string; type: string; title: string }[];
};

type VersionView = {
  id: string;
  challengeId: string;
  state: string;
  type: string;
  title: string;
  instructionsMarkdown: string;
  publicConfig: { options?: { id: string; markdown: string }[] };
  configuration?: {
    correctOptionIds?: string[];
    correctBoolean?: boolean;
    scoring?: string;
    penalizeExtra?: boolean;
    authorNotes?: string;
  };
  criteria?: StoredCriterion[];
  prerequisites?: string[];
  difficulty?: string;
  estimatedDurationSeconds?: number;
  skills?: string[];
  tags?: string[];
  categoryId?: string | null;
  categoryName?: string | null;
  assets?: AssetRow[];
  version: number;
};

type AssetRow = {
  id: string;
  kind: string;
  visibility: string;
  mediaType: string;
  byteSize: number;
};

type CategoryRow = { id: string; name: string };

type PreviewView = {
  id: string;
  type: string;
  title: string;
  instructionsMarkdown: string;
  publicConfig: { options?: { id: string; markdown: string }[] };
  assets?: AssetRow[];
};

type ChallengeRow = { id: string };
type PublishedOption = { id: string; title: string };

const schema = z.object({
  title: z.string().trim().min(1, challengeMessages.required).max(200),
  instructionsMarkdown: z.string().trim().min(1, challengeMessages.required).max(20000),
  optionA: z.string().trim().max(4000),
  optionB: z.string().trim().max(4000),
  optionC: z.string().trim().max(4000),
  correct: z.string().min(1, challengeMessages.required),
  scoring: z.enum(["all_or_nothing", "proportional"]),
  penalizeExtra: z.boolean(),
  difficulty: z.enum(DIFFICULTIES),
  estimatedDurationSeconds: z.string(),
  skills: z.string().max(800),
  tags: z.string().max(800),
  categoryName: z.string().trim().max(80),
  criteria: z.array(
    z.object({
      key: z.string(),
      name: z.string(),
      weight: z.string(),
      maxScore: z.string(),
      notes: z.string().max(4000),
    }),
  ),
  authorNotes: z.string().max(8000),
}).superRefine((value, ctx) => {
  const duration = Number(value.estimatedDurationSeconds);
  if (!Number.isInteger(duration) || duration < 60 || duration > 86400) {
    ctx.addIssue({ code: "custom", path: ["estimatedDurationSeconds"], message: challengeMessages.durationInvalid });
  }
});

type Values = z.infer<typeof schema>;

function stateBadge(state: string) {
  if (state === "published") return { tone: "success" as const, label: challengeMessages.statePublished };
  if (state === "in_review") return { tone: "info" as const, label: challengeMessages.stateReview };
  if (state === "archived") return { tone: "warning" as const, label: challengeMessages.stateArchived };
  return { tone: "neutral" as const, label: challengeMessages.stateDraft };
}

function CandidatePreview({ preview }: { preview: PreviewView }) {
  const options = preview.publicConfig.options ?? [];
  return (
    <section aria-labelledby="candidate-preview" className="grid gap-3 rounded-lg border border-border bg-surface p-5">
      <div className="flex flex-wrap items-center gap-2">
        <h2 id="candidate-preview" className="text-base font-semibold">
          {challengeMessages.preview}
        </h2>
        <StatusBadge tone="info">{challengeMessages.previewBadge}</StatusBadge>
      </div>
      <p className="text-sm text-muted">{challengeMessages.previewHint}</p>
      <h3 className="text-lg font-semibold">{preview.title}</h3>
      <Markdown source={preview.instructionsMarkdown} className="text-sm" />
      {options.length > 0 ? (
        <ol className="grid gap-2">
          {options.map((option) => (
            <li key={option.id} className="rounded-md border border-border px-3 py-2 text-sm">
              <span className="font-medium uppercase">{option.id}.</span>{" "}
              <Markdown inline source={option.markdown} />
            </li>
          ))}
        </ol>
      ) : null}
      {(preview.assets ?? []).length > 0 ? (
        <ul className="grid gap-2">
          {(preview.assets ?? []).map((asset) => (
            <li key={asset.id} className="text-sm">
              {asset.kind} · {asset.mediaType}
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}

async function uploadAsset(versionId: string, kind: string, file: File) {
  const csrf = document.cookie
    .split("; ")
    .find((part) => part.startsWith("sf_csrf="))
    ?.slice("sf_csrf=".length);
  const body = new FormData();
  body.set("kind", kind);
  body.set("file", file);
  const response = await fetch(`/api/v1/challenge-versions/${versionId}/assets`, {
    method: "POST",
    credentials: "include",
    headers: csrf ? { "x-csrf-token": decodeURIComponent(csrf) } : undefined,
    body,
  });
  const text = await response.text();
  let payload: { detail?: string; title?: string; correlationId?: string } | null = null;
  try {
    payload = text ? JSON.parse(text) : null;
  } catch {
    payload = null;
  }
  if (!response.ok) {
    throw new ApiError(payload?.detail || payload?.title || `Request failed (${response.status})`, response.status, payload?.correlationId ?? null);
  }
  return payload as AssetRow;
}

export function ChallengeEditorScreen() {
  const params = useParams<{ challengeId: string }>();
  const challengeId = params.challengeId;
  const router = useRouter();
  const { organization, permissions } = useStaffSession();
  const queryClient = useQueryClient();
  const canWrite = permissions.has("challenges.write");
  const canPublish = permissions.has("challenges.publish");

  const challengeQuery = useQuery({
    queryKey: ["org", organization.slug, "challenges", challengeId],
    queryFn: () => api<ChallengeDetail>(`/api/v1/challenges/${challengeId}`),
  });
  const latest = challengeQuery.data?.versions[0];
  const versionQuery = useQuery({
    queryKey: ["org", organization.slug, "challenge-versions", latest?.id],
    queryFn: () => api<VersionView>(`/api/v1/challenge-versions/${latest?.id}`),
    enabled: Boolean(latest?.id),
  });
  const previewQuery = useQuery({
    queryKey: ["org", organization.slug, "challenge-preview", latest?.id],
    queryFn: () => api<PreviewView>(`/api/v1/challenge-versions/${latest?.id}:preview`),
    enabled: Boolean(latest?.id) && canWrite,
  });
  const libraryQuery = useQuery({
    queryKey: ["org", organization.slug, "challenges"],
    queryFn: () => api<{ data: ChallengeRow[] }>("/api/v1/challenges"),
    enabled: canWrite,
  });
  const categoriesKey = ["org", organization.slug, "challenge-categories"] as const;
  const categoriesQuery = useQuery({
    queryKey: categoriesKey,
    queryFn: () => api<{ data: CategoryRow[] }>("/api/v1/challenge-categories"),
    enabled: canWrite,
  });
  const publishedQuery = useQuery({
    queryKey: ["org", organization.slug, "published-challenge-versions", libraryQuery.data?.data.map((row) => row.id).join(",") ?? ""],
    enabled: canWrite && Boolean(libraryQuery.data),
    queryFn: async () => {
      const rows = libraryQuery.data?.data ?? [];
      const details = await Promise.all(rows.map((row) => api<ChallengeDetail>(`/api/v1/challenges/${row.id}`)));
      return details.flatMap((detail) => {
        const published = detail.versions.find((item) => item.state === "published");
        return published ? [{ id: published.id, title: published.title }] : [];
      });
    },
  });
  const [selectedPrerequisites, setSelectedPrerequisites] = useState<string[]>([]);
  const [assetKind, setAssetKind] = useState("starter");
  const [assetFile, setAssetFile] = useState<File | null>(null);

  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      title: "",
      instructionsMarkdown: "",
      optionA: "",
      optionB: "",
      optionC: "",
      correct: "a",
      scoring: "all_or_nothing",
      penalizeExtra: false,
      difficulty: "intermediate",
      estimatedDurationSeconds: "600",
      skills: "",
      tags: "",
      categoryName: "",
      criteria: DEFAULT_RUBRIC.map((row) => ({ ...row })),
      authorNotes: "",
    },
  });
  const criteriaFields = useFieldArray({ control: form.control, name: "criteria" });

  useEffect(() => {
    const version = versionQuery.data;
    if (!version) return;
    const options = version.publicConfig.options ?? [];
    form.reset({
      title: version.title,
      instructionsMarkdown: version.instructionsMarkdown,
      optionA: options[0]?.markdown ?? "",
      optionB: options[1]?.markdown ?? "",
      optionC: options[2]?.markdown ?? "",
      correct:
        version.type === "multiple_choice"
          ? (version.configuration?.correctOptionIds ?? []).join(",")
          : (version.configuration?.correctOptionIds?.[0] ?? (version.configuration?.correctBoolean === false ? "false" : "a")),
      scoring: version.configuration?.scoring === "proportional" ? "proportional" : "all_or_nothing",
      penalizeExtra: Boolean(version.configuration?.penalizeExtra),
      difficulty: DIFFICULTIES.includes(version.difficulty as (typeof DIFFICULTIES)[number])
        ? (version.difficulty as (typeof DIFFICULTIES)[number])
        : "intermediate",
      estimatedDurationSeconds: String(version.estimatedDurationSeconds ?? 600),
      skills: joinList(version.skills),
      tags: joinList(version.tags),
      categoryName: "",
      criteria: rubricFromStored(version.criteria),
      authorNotes: version.configuration?.authorNotes ?? "",
    });
    setSelectedPrerequisites(version.prerequisites ?? []);
  }, [form, versionQuery.data]);

  const save = useMutation({
    mutationFn: (values: Values) => {
      const version = versionQuery.data;
      if (!version) throw new Error("missing version");
      const body: Record<string, unknown> = {
        version: version.version,
        title: values.title,
        instructionsMarkdown: values.instructionsMarkdown,
        difficulty: values.difficulty,
        estimatedDurationSeconds: Number(values.estimatedDurationSeconds),
        skills: splitList(values.skills),
        tags: splitList(values.tags),
      };
      if (version.type === "single_choice" || version.type === "multiple_choice") {
        const options = [
          { id: "a", markdown: values.optionA },
          { id: "b", markdown: values.optionB },
        ];
        if (values.optionC) options.push({ id: "c", markdown: values.optionC });
        body.options = options;
        body.correctOptionIds = version.type === "multiple_choice" ? values.correct.split(",").map((item) => item.trim()) : [values.correct];
      }
      if (version.type === "multiple_choice") {
        body.scoring = values.scoring;
        body.penalizeExtra = values.scoring === "proportional" && values.penalizeExtra;
      }
      if (version.type === "true_false") body.correctOptionIds = [values.correct];
      if (isRubricType(version.type)) {
        if (!rubricRowsValid(values.criteria)) throw new Error(challengeMessages.rubricInvalid);
        body.criteria = rubricPayload(values.criteria);
        body.authorNotes = values.authorNotes.trim();
      }
      return api<VersionView>(`/api/v1/challenge-versions/${version.id}`, { method: "PATCH", body: JSON.stringify(body) });
    },
    onSuccess: async () => {
      notify.success(challengeMessages.saved);
      await queryClient.invalidateQueries({ queryKey: ["org", organization.slug] });
    },
    onError: (error) => notify.error(error),
  });

  const publish = useMutation({
    mutationFn: () => api(`/api/v1/challenge-versions/${latest?.id}:publish`, { method: "POST" }),
    onSuccess: async () => {
      notify.success(challengeMessages.published);
      await queryClient.invalidateQueries({ queryKey: ["org", organization.slug] });
    },
    onError: (error) => notify.error(error),
  });
  const submitReview = useMutation({
    mutationFn: () => api(`/api/v1/challenge-versions/${latest?.id}:submit-review`, { method: "POST" }),
    onSuccess: async () => {
      notify.success(challengeMessages.submittedReview);
      await queryClient.invalidateQueries({ queryKey: ["org", organization.slug] });
    },
    onError: (error) => notify.error(error),
  });
  const archive = useMutation({
    mutationFn: () => api(`/api/v1/challenge-versions/${latest?.id}:archive`, { method: "POST" }),
    onSuccess: async () => {
      notify.success(challengeMessages.archived);
      await queryClient.invalidateQueries({ queryKey: ["org", organization.slug] });
    },
    onError: (error) => notify.error(error),
  });
  const duplicate = useMutation({
    mutationFn: () => api<{ challengeId: string }>(`/api/v1/challenges/${challengeId}:duplicate`, { method: "POST" }),
    onSuccess: async (created) => {
      notify.success(challengeMessages.duplicated);
      await queryClient.invalidateQueries({ queryKey: ["org", organization.slug] });
      router.push(organizationHref(organization.slug, `/challenges/${created.challengeId}`));
    },
    onError: (error) => notify.error(error),
  });
  const newVersion = useMutation({
    mutationFn: () => api(`/api/v1/challenges/${challengeId}/versions`, { method: "POST" }),
    onSuccess: async () => {
      notify.success(challengeMessages.newVersionCreated);
      await queryClient.invalidateQueries({ queryKey: ["org", organization.slug] });
    },
    onError: (error) => notify.error(error),
  });
  const savePrerequisites = useMutation({
    mutationFn: () => {
      const version = versionQuery.data;
      if (!version) throw new Error("missing version");
      return api(`/api/v1/challenge-versions/${version.id}/prerequisites`, {
        method: "PUT",
        body: JSON.stringify({ prerequisiteVersionIds: selectedPrerequisites }),
      });
    },
    onSuccess: async () => {
      notify.success(challengeMessages.prerequisitesSaved);
      await queryClient.invalidateQueries({ queryKey: ["org", organization.slug] });
    },
    onError: (error) => notify.error(error),
  });
  const createCategory = useMutation({
    mutationFn: (name: string) => api<CategoryRow>("/api/v1/challenge-categories", { method: "POST", body: JSON.stringify({ name }) }),
    onSuccess: async () => {
      notify.success(challengeMessages.categoryCreated);
      form.setValue("categoryName", "");
      await queryClient.invalidateQueries({ queryKey: categoriesKey });
    },
    onError: (error) => notify.error(error),
  });
  const upload = useMutation({
    mutationFn: () => {
      const version = versionQuery.data;
      if (!version) throw new Error("missing version");
      if (!assetFile) throw new Error(challengeMessages.assetFileRequired);
      return uploadAsset(version.id, assetKind, assetFile);
    },
    onSuccess: async () => {
      notify.success(challengeMessages.assetUploaded);
      setAssetFile(null);
      await queryClient.invalidateQueries({ queryKey: ["org", organization.slug] });
    },
    onError: (error) => notify.error(error),
  });

  if (challengeQuery.isPending || (latest && versionQuery.isPending)) {
    return (
      <div aria-busy="true" className="grid gap-3">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-40" />
      </div>
    );
  }
  if (challengeQuery.isError || versionQuery.isError) {
    const error = (challengeQuery.error ?? versionQuery.error) as unknown;
    return (
      <ErrorState
        title={challengeMessages.notFound}
        message={error instanceof ApiError ? error.message : undefined}
        correlationId={error instanceof ApiError ? error.correlationId : null}
        onRetry={() => {
          void challengeQuery.refetch();
          void versionQuery.refetch();
        }}
      />
    );
  }

  const version = versionQuery.data;
  if (!version) {
    return <ErrorState title={challengeMessages.notFound} />;
  }
  const editable = canWrite && (version.state === "draft" || version.state === "in_review");
  const state = stateBadge(version.state);
  const preview = previewQuery.data;
  const previewSafe = preview && !JSON.stringify(preview).includes("correctOptionIds") ? preview : null;
  const publishedOptions = (publishedQuery.data ?? []).filter((item) => item.id !== version.id);
  const recordedPrerequisites = version.prerequisites ?? [];

  return (
    <div className="grid gap-6">
      <PageHeader
        title={version.title}
        description={challengeQuery.data?.slug}
        actions={<StatusBadge tone={state.tone}>{state.label}</StatusBadge>}
      />
      <Link href={organizationHref(organization.slug, "/challenges")} className="text-sm text-accent underline">
        {challengeMessages.back}
      </Link>
      {!canWrite ? <Callout title={challengeMessages.readOnly} /> : null}
      {editable ? (
        <Card>
          <CardHeader title={challengeMessages.createTitle} description={challengeMessages.createDescription} />
          <CardBody>
            <form className="grid max-w-2xl gap-4" onSubmit={form.handleSubmit((values) => save.mutate(values))} noValidate>
              <Field label={challengeMessages.itemTitle} error={form.formState.errors.title?.message}>
                <Input {...form.register("title")} />
              </Field>
              <Field label={challengeMessages.instructions} error={form.formState.errors.instructionsMarkdown?.message}>
                <Textarea {...form.register("instructionsMarkdown")} />
              </Field>
              {version.type === "single_choice" || version.type === "multiple_choice" ? (
                <>
                  <Field label={challengeMessages.optionA} error={form.formState.errors.optionA?.message}>
                    <Input {...form.register("optionA")} />
                  </Field>
                  <Field label={challengeMessages.optionB} error={form.formState.errors.optionB?.message}>
                    <Input {...form.register("optionB")} />
                  </Field>
                  <Field label={challengeMessages.optionC} error={form.formState.errors.optionC?.message}>
                    <Input {...form.register("optionC")} />
                  </Field>
                  <Field label={challengeMessages.correct} error={form.formState.errors.correct?.message}>
                    {version.type === "single_choice" ? (
                      <Select {...form.register("correct")}>
                        <option value="a">A</option>
                        <option value="b">B</option>
                        <option value="c">C</option>
                      </Select>
                    ) : (
                      <Input {...form.register("correct")} />
                    )}
                  </Field>
                </>
              ) : null}
              {version.type === "multiple_choice" ? (
                <>
                  <Field label={challengeMessages.scoring} error={form.formState.errors.scoring?.message}>
                    <Select {...form.register("scoring")}>
                      <option value="all_or_nothing">{challengeMessages.scoringAllOrNothing}</option>
                      <option value="proportional">{challengeMessages.scoringProportional}</option>
                    </Select>
                  </Field>
                  <Field label={challengeMessages.penalizeExtra} hint={challengeMessages.penalizeExtraHint}>
                    <Checkbox {...form.register("penalizeExtra")} />
                  </Field>
                </>
              ) : null}
              {version.type === "true_false" ? (
                <Field label={challengeMessages.correct} error={form.formState.errors.correct?.message}>
                  <Select {...form.register("correct")}>
                    <option value="true">{challengeMessages.correctTrue}</option>
                    <option value="false">{challengeMessages.correctFalse}</option>
                  </Select>
                </Field>
              ) : null}
              {isRubricType(version.type) ? (
                <RubricFields
                  fields={criteriaFields.fields}
                  register={form.register}
                  errors={form.formState.errors}
                  append={criteriaFields.append}
                  remove={criteriaFields.remove}
                />
              ) : null}
              <Field label={challengeMessages.difficulty} error={form.formState.errors.difficulty?.message}>
                <Select {...form.register("difficulty")}>
                  <option value="beginner">{challengeMessages.difficultyBeginner}</option>
                  <option value="intermediate">{challengeMessages.difficultyIntermediate}</option>
                  <option value="advanced">{challengeMessages.difficultyAdvanced}</option>
                  <option value="expert">{challengeMessages.difficultyExpert}</option>
                </Select>
              </Field>
              <Field
                label={challengeMessages.duration}
                hint={challengeMessages.durationHint}
                error={form.formState.errors.estimatedDurationSeconds?.message}
              >
                <Input inputMode="numeric" {...form.register("estimatedDurationSeconds")} />
              </Field>
              <Field label={challengeMessages.skills} hint={challengeMessages.listHint} error={form.formState.errors.skills?.message}>
                <Input {...form.register("skills")} />
              </Field>
              <Field label={challengeMessages.tags} hint={challengeMessages.listHint} error={form.formState.errors.tags?.message}>
                <Input {...form.register("tags")} />
              </Field>
              <div className="flex flex-wrap gap-3">
                <Button type="submit" pending={save.isPending}>
                  {challengeMessages.saveDraft}
                </Button>
                {version.state === "draft" ? (
                  <Button type="button" variant="secondary" pending={submitReview.isPending} onClick={() => submitReview.mutate()}>
                    {challengeMessages.submitReview}
                  </Button>
                ) : null}
                {canPublish ? (
                  <ConfirmDialog
                    trigger={<Button variant="secondary">{challengeMessages.publish}</Button>}
                    title={challengeMessages.publishTitle}
                    description={challengeMessages.publishBody}
                    confirmLabel={challengeMessages.publish}
                    onConfirm={() => publish.mutateAsync()}
                  />
                ) : null}
              </div>
            </form>
          </CardBody>
        </Card>
      ) : canWrite ? (
        <Card>
          <CardHeader title={challengeMessages.metadata} description={challengeMessages.metadataFrozen} />
          <CardBody>
            <dl className="grid max-w-2xl gap-2 text-sm">
              <div>
                <dt className="text-muted">{challengeMessages.difficulty}</dt>
                <dd>{version.difficulty ?? "—"}</dd>
              </div>
              <div>
                <dt className="text-muted">{challengeMessages.duration}</dt>
                <dd>{version.estimatedDurationSeconds ?? "—"}</dd>
              </div>
              <div>
                <dt className="text-muted">{challengeMessages.skills}</dt>
                <dd>{joinList(version.skills) || "—"}</dd>
              </div>
              <div>
                <dt className="text-muted">{challengeMessages.tags}</dt>
                <dd>{joinList(version.tags) || "—"}</dd>
              </div>
              <div>
                <dt className="text-muted">{challengeMessages.category}</dt>
                <dd>{version.categoryName || challengeMessages.categoryNone}</dd>
              </div>
            </dl>
            {isRubricType(version.type) ? (
              <div className="mt-4">
                <RubricSummary criteria={version.criteria ?? []} authorNotes={version.configuration?.authorNotes} />
              </div>
            ) : null}
            {version.type === "multiple_choice" && version.configuration?.scoring ? (
              <p className="mt-4 text-sm">
                {challengeMessages.scoring}:{" "}
                {version.configuration.scoring === "proportional" ? challengeMessages.scoringProportional : challengeMessages.scoringAllOrNothing}
                {version.configuration.penalizeExtra ? ` · ${challengeMessages.penalizeExtra}` : ""}
              </p>
            ) : null}
          </CardBody>
        </Card>
      ) : canPublish && (version.state === "draft" || version.state === "in_review") ? (
        <ConfirmDialog
          trigger={<Button>{challengeMessages.publish}</Button>}
          title={challengeMessages.publishTitle}
          description={challengeMessages.publishBody}
          confirmLabel={challengeMessages.publish}
          onConfirm={() => publish.mutateAsync()}
        />
      ) : null}
      {(canPublish && version.state === "published") || (canWrite && (version.state === "published" || version.state === "archived")) ? (
        <div className="flex flex-wrap gap-3">
          {canPublish && version.state === "published" ? (
            <ConfirmDialog
              trigger={<Button variant="secondary">{challengeMessages.archive}</Button>}
              title={challengeMessages.archiveTitle}
              description={challengeMessages.archiveBody}
              confirmLabel={challengeMessages.archive}
              tone="danger"
              onConfirm={() => archive.mutateAsync()}
            />
          ) : null}
          {canWrite && (version.state === "published" || version.state === "archived") ? (
            <ConfirmDialog
              trigger={<Button variant="secondary">{challengeMessages.newVersion}</Button>}
              title={challengeMessages.newVersionTitle}
              description={challengeMessages.newVersionBody}
              confirmLabel={challengeMessages.newVersion}
              onConfirm={() => newVersion.mutateAsync()}
            />
          ) : null}
          {canWrite && (version.state === "published" || version.state === "archived") ? (
            <ConfirmDialog
              trigger={<Button variant="secondary">{challengeMessages.duplicate}</Button>}
              title={challengeMessages.duplicateTitle}
              description={challengeMessages.duplicateBody}
              confirmLabel={challengeMessages.duplicate}
              onConfirm={() => duplicate.mutateAsync()}
            />
          ) : null}
        </div>
      ) : null}
      {canWrite ? (
        <Card>
          <CardHeader title={challengeMessages.category} description={challengeMessages.categoryEditorHint} />
          <CardBody>
            <p className="mb-4 text-sm">
              {challengeMessages.category}: {version.categoryName || challengeMessages.categoryNone}
            </p>
            {(categoriesQuery.data?.data ?? []).length > 0 ? (
              <ul className="mb-4 grid gap-1 text-sm">
                {(categoriesQuery.data?.data ?? []).map((category) => (
                  <li key={category.id}>{category.name}</li>
                ))}
              </ul>
            ) : (
              <p className="mb-4 text-sm text-muted">{challengeMessages.categoryEmpty}</p>
            )}
            <form
              className="grid max-w-xl gap-4"
              onSubmit={(event) => {
                event.preventDefault();
                const name = form.getValues("categoryName").trim();
                if (!name) {
                  form.setError("categoryName", { message: challengeMessages.required });
                  return;
                }
                createCategory.mutate(name);
              }}
            >
              <Field label={challengeMessages.categoryName} error={form.formState.errors.categoryName?.message}>
                <Input {...form.register("categoryName")} />
              </Field>
              <div>
                <Button type="submit" pending={createCategory.isPending}>
                  {challengeMessages.categoryCreate}
                </Button>
              </div>
            </form>
          </CardBody>
        </Card>
      ) : null}
      {canWrite && editable ? (
        <Card>
          <CardHeader title={challengeMessages.prerequisites} description={challengeMessages.prerequisitesHint} />
          <CardBody>
            <form
              className="grid max-w-2xl gap-4"
              onSubmit={(event) => {
                event.preventDefault();
                savePrerequisites.mutate();
              }}
            >
              <fieldset className="grid gap-2">
                <legend className="text-sm font-medium text-foreground">{challengeMessages.prerequisites}</legend>
                {publishedOptions.length === 0 ? (
                  <p className="text-sm text-muted">{challengeMessages.prerequisitesEmpty}</p>
                ) : (
                  publishedOptions.map((option) => {
                    const checked = selectedPrerequisites.includes(option.id);
                    return (
                      <label key={option.id} className="flex items-center gap-2 text-sm">
                        <Checkbox
                          checked={checked}
                          onChange={() =>
                            setSelectedPrerequisites((current) =>
                              checked ? current.filter((id) => id !== option.id) : [...current, option.id],
                            )
                          }
                        />
                        {option.title}
                      </label>
                    );
                  })
                )}
              </fieldset>
              <div>
                <Button type="submit" pending={savePrerequisites.isPending}>
                  {challengeMessages.savePrerequisites}
                </Button>
              </div>
            </form>
          </CardBody>
        </Card>
      ) : canWrite ? (
        <Card>
          <CardHeader title={challengeMessages.prerequisites} description={challengeMessages.prerequisitesHint} />
          <CardBody>
            {recordedPrerequisites.length === 0 ? (
              <p className="text-sm text-muted">{challengeMessages.prerequisitesNone}</p>
            ) : (
              <ul className="grid gap-2">
                {recordedPrerequisites.map((id) => (
                  <li key={id} className="text-sm">
                    {publishedOptions.find((option) => option.id === id)?.title ?? id}
                  </li>
                ))}
              </ul>
            )}
          </CardBody>
        </Card>
      ) : null}
      {canWrite ? (
        <Card>
          <CardHeader title={challengeMessages.assets} description={challengeMessages.assetsHint} />
          <CardBody>
            {(version.assets ?? []).length === 0 ? (
              <p className="mb-4 text-sm text-muted">{challengeMessages.assetsEmpty}</p>
            ) : (
              <ul className="mb-4 grid gap-2 text-sm">
                {(version.assets ?? []).map((asset) => (
                  <li key={asset.id}>
                    {asset.kind} · {asset.visibility} · {asset.mediaType}
                  </li>
                ))}
              </ul>
            )}
            {editable ? (
              <form
                className="grid max-w-xl gap-4"
                onSubmit={(event) => {
                  event.preventDefault();
                  upload.mutate();
                }}
              >
                <Field label={challengeMessages.assetKind}>
                  <Select value={assetKind} onChange={(event) => setAssetKind(event.target.value)}>
                    <option value="starter">{challengeMessages.assetStarter}</option>
                    <option value="resource">{challengeMessages.assetResource}</option>
                    <option value="setup">{challengeMessages.assetSetup}</option>
                    <option value="test">{challengeMessages.assetTest}</option>
                    <option value="policy">{challengeMessages.assetPolicy}</option>
                    <option value="solution">{challengeMessages.assetSolution}</option>
                  </Select>
                </Field>
                <Field label={challengeMessages.assetFile} hint={challengeMessages.assetFileHint}>
                  <Input
                    type="file"
                    accept=".txt,.md,.json,.pdf,.zip,.png,.jpg,.jpeg,text/plain,text/markdown,application/json,application/pdf,application/zip,image/png,image/jpeg"
                    onChange={(event) => setAssetFile(event.target.files?.[0] ?? null)}
                  />
                </Field>
                <div>
                  <Button type="submit" pending={upload.isPending}>
                    {challengeMessages.assetUpload}
                  </Button>
                </div>
              </form>
            ) : (
              <p className="text-sm text-muted">{challengeMessages.assetsFrozen}</p>
            )}
          </CardBody>
        </Card>
      ) : null}
      {canWrite && version.configuration ? (
        <Callout title={challengeMessages.authorKey}>
          <p>{challengeMessages.authorKeyHint}</p>
          <p className="mt-2 font-mono text-xs">
            {(version.configuration.correctOptionIds ?? []).join(", ") ||
              (version.configuration.correctBoolean === true
                ? challengeMessages.correctTrue
                : version.configuration.correctBoolean === false
                  ? challengeMessages.correctFalse
                  : "—")}
          </p>
        </Callout>
      ) : null}
      {previewSafe ? <CandidatePreview preview={previewSafe} /> : null}
      {canWrite && previewQuery.isError ? (
        <ErrorState
          message={previewQuery.error instanceof ApiError ? previewQuery.error.message : undefined}
          correlationId={previewQuery.error instanceof ApiError ? previewQuery.error.correlationId : null}
          onRetry={() => void previewQuery.refetch()}
        />
      ) : null}
    </div>
  );
}

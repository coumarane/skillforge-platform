"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useFieldArray, useForm } from "react-hook-form";
import { z } from "zod";
import { PageHeader } from "@/components/page-header";
import { RubricFields } from "@/components/rubric-fields";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Checkbox, Input, Select, Textarea } from "@/components/ui/input";
import { notify } from "@/components/ui/toast";
import { api } from "@/lib/api";
import { DIFFICULTIES, splitList } from "@/lib/challenge-metadata";
import { challengeMessages } from "@/lib/messages";
import { organizationHref } from "@/lib/navigation";
import { DEFAULT_RUBRIC, isRubricType, rubricPayload, rubricRowsValid } from "@/lib/rubric";
import { useStaffSession } from "@/lib/session";

const TYPES = ["single_choice", "multiple_choice", "true_false", "free_text", "scenario"] as const;

type CategoryRow = { id: string; name: string };

const schema = z
  .object({
    slug: z
      .string()
      .trim()
      .min(1, challengeMessages.required)
      .max(80)
      .regex(/^[a-z0-9]+(?:-[a-z0-9]+)*$/, challengeMessages.slugInvalid),
    title: z.string().trim().min(1, challengeMessages.required).max(200),
    type: z.enum(TYPES),
    instructionsMarkdown: z.string().trim().min(1, challengeMessages.required).max(20000),
    optionA: z.string().trim().max(4000),
    optionB: z.string().trim().max(4000),
    optionC: z.string().trim().max(4000),
    correct: z.string(),
    scoring: z.enum(["all_or_nothing", "proportional"]),
    penalizeExtra: z.boolean(),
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
    difficulty: z.enum(DIFFICULTIES),
    estimatedDurationSeconds: z.string(),
    skills: z.string().max(800),
    tags: z.string().max(800),
    categoryId: z.string(),
    categoryName: z.string().trim().max(80),
  })
  .superRefine((value, ctx) => {
    if (value.type === "single_choice" || value.type === "multiple_choice") {
      if (!value.optionA) ctx.addIssue({ code: "custom", path: ["optionA"], message: challengeMessages.required });
      if (!value.optionB) ctx.addIssue({ code: "custom", path: ["optionB"], message: challengeMessages.required });
      if (!value.correct) ctx.addIssue({ code: "custom", path: ["correct"], message: challengeMessages.required });
    }
    if (value.type === "true_false" && value.correct !== "true" && value.correct !== "false") {
      ctx.addIssue({ code: "custom", path: ["correct"], message: challengeMessages.required });
    }
    if (isRubricType(value.type) && !rubricRowsValid(value.criteria)) {
      ctx.addIssue({ code: "custom", path: ["criteria"], message: challengeMessages.rubricInvalid });
    }
    const duration = Number(value.estimatedDurationSeconds);
    if (!Number.isInteger(duration) || duration < 60 || duration > 86400) {
      ctx.addIssue({ code: "custom", path: ["estimatedDurationSeconds"], message: challengeMessages.durationInvalid });
    }
  });

type Values = z.infer<typeof schema>;

function payload(values: Values) {
  const body: Record<string, unknown> = {
    slug: values.slug,
    type: values.type,
    title: values.title,
    instructionsMarkdown: values.instructionsMarkdown,
    difficulty: values.difficulty,
    estimatedDurationSeconds: Number(values.estimatedDurationSeconds),
    skills: splitList(values.skills),
    tags: splitList(values.tags),
  };
  if (values.categoryId) body.categoryId = values.categoryId;
  if (values.type === "single_choice" || values.type === "multiple_choice") {
    const options = [
      { id: "a", markdown: values.optionA },
      { id: "b", markdown: values.optionB },
    ];
    if (values.optionC) options.push({ id: "c", markdown: values.optionC });
    body.options = options;
    body.correctOptionIds = values.type === "multiple_choice" ? values.correct.split(",").map((item) => item.trim()) : [values.correct];
  }
  if (values.type === "multiple_choice") {
    body.scoring = values.scoring;
    body.penalizeExtra = values.scoring === "proportional" && values.penalizeExtra;
  }
  if (values.type === "true_false") body.correctOptionIds = [values.correct];
  if (isRubricType(values.type)) {
    body.criteria = rubricPayload(values.criteria);
    body.authorNotes = values.authorNotes.trim();
  }
  return body;
}

export function ChallengeCreateScreen() {
  const { organization, permissions } = useStaffSession();
  const router = useRouter();
  const queryClient = useQueryClient();
  const categoriesKey = ["org", organization.slug, "challenge-categories"] as const;
  const categories = useQuery({
    queryKey: categoriesKey,
    queryFn: () => api<{ data: CategoryRow[] }>("/api/v1/challenge-categories"),
    enabled: permissions.has("challenges.write"),
  });
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      slug: "",
      title: "",
      type: "single_choice",
      instructionsMarkdown: "",
      optionA: "",
      optionB: "",
      optionC: "",
      correct: "a",
      scoring: "all_or_nothing",
      penalizeExtra: false,
      criteria: DEFAULT_RUBRIC.map((row) => ({ ...row })),
      authorNotes: "",
      difficulty: "intermediate",
      estimatedDurationSeconds: "600",
      skills: "",
      tags: "",
      categoryId: "",
      categoryName: "",
    },
  });
  const type = form.watch("type");
  const criteria = useFieldArray({ control: form.control, name: "criteria" });
  const create = useMutation({
    mutationFn: (values: Values) =>
      api<{ challengeId: string; versionId: string }>("/api/v1/challenges", { method: "POST", body: JSON.stringify(payload(values)) }),
    onSuccess: (created) => {
      notify.success(challengeMessages.created);
      router.push(organizationHref(organization.slug, `/challenges/${created.challengeId}`));
    },
    onError: (error) => notify.error(error),
  });
  const createCategory = useMutation({
    mutationFn: (name: string) => api<CategoryRow>("/api/v1/challenge-categories", { method: "POST", body: JSON.stringify({ name }) }),
    onSuccess: async (created) => {
      notify.success(challengeMessages.categoryCreated);
      form.setValue("categoryId", created.id);
      form.setValue("categoryName", "");
      await queryClient.invalidateQueries({ queryKey: categoriesKey });
    },
    onError: (error) => notify.error(error),
  });

  if (!permissions.has("challenges.write")) {
    return (
      <div className="grid gap-4">
        <PageHeader title={challengeMessages.createTitle} description={challengeMessages.readOnly} />
        <Link href={organizationHref(organization.slug, "/challenges")} className="text-sm text-accent underline">
          {challengeMessages.back}
        </Link>
      </div>
    );
  }

  return (
    <div className="grid gap-6">
      <PageHeader title={challengeMessages.createTitle} description={challengeMessages.createDescription} />
      <Card>
        <CardBody>
          <form className="grid max-w-2xl gap-4" onSubmit={form.handleSubmit((values) => create.mutate(values))} noValidate>
            <Field label={challengeMessages.slug} hint={challengeMessages.slugHint} error={form.formState.errors.slug?.message}>
              <Input autoComplete="off" {...form.register("slug")} />
            </Field>
            <Field label={challengeMessages.itemTitle} error={form.formState.errors.title?.message}>
              <Input {...form.register("title")} />
            </Field>
            <Field label={challengeMessages.type} error={form.formState.errors.type?.message}>
              <Select {...form.register("type")}>
                <option value="single_choice">{challengeMessages.typeSingle}</option>
                <option value="multiple_choice">{challengeMessages.typeMultiple}</option>
                <option value="true_false">{challengeMessages.typeTrueFalse}</option>
                <option value="free_text">{challengeMessages.typeFreeText}</option>
                <option value="scenario">{challengeMessages.typeScenario}</option>
              </Select>
            </Field>
            <Field label={challengeMessages.instructions} error={form.formState.errors.instructionsMarkdown?.message}>
              <Textarea {...form.register("instructionsMarkdown")} />
            </Field>
            {type === "single_choice" || type === "multiple_choice" ? (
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
                <Field
                  label={challengeMessages.correct}
                  hint={type === "multiple_choice" ? "Comma-separated option ids, for example a,b." : undefined}
                  error={form.formState.errors.correct?.message}
                >
                  {type === "single_choice" ? (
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
            {type === "multiple_choice" ? (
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
            {type === "true_false" ? (
              <Field label={challengeMessages.correct} error={form.formState.errors.correct?.message}>
                <Select {...form.register("correct")}>
                  <option value="true">{challengeMessages.correctTrue}</option>
                  <option value="false">{challengeMessages.correctFalse}</option>
                </Select>
              </Field>
            ) : null}
            {isRubricType(type) ? (
              <>
                {form.formState.errors.criteria?.message || form.formState.errors.criteria?.root?.message ? (
                  <p className="text-sm text-danger" role="alert">
                    {form.formState.errors.criteria.message ?? form.formState.errors.criteria.root?.message}
                  </p>
                ) : null}
                <RubricFields
                  fields={criteria.fields}
                  register={form.register}
                  errors={form.formState.errors}
                  append={criteria.append}
                  remove={criteria.remove}
                />
              </>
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
            <Field label={challengeMessages.category} error={form.formState.errors.categoryId?.message}>
              <Select {...form.register("categoryId")}>
                <option value="">{challengeMessages.categoryNone}</option>
                {(categories.data?.data ?? []).map((category) => (
                  <option key={category.id} value={category.id}>
                    {category.name}
                  </option>
                ))}
              </Select>
            </Field>
            <div className="flex flex-wrap gap-3">
              <Button type="submit" pending={create.isPending}>
                {challengeMessages.saveDraft}
              </Button>
              <Link href={organizationHref(organization.slug, "/challenges")} className="inline-flex h-9 items-center text-sm text-accent underline">
                {challengeMessages.back}
              </Link>
            </div>
          </form>
        </CardBody>
      </Card>
      <Card>
        <CardHeader title={challengeMessages.categoryCreate} description={challengeMessages.categoryCreateHint} />
        <CardBody>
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
    </div>
  );
}

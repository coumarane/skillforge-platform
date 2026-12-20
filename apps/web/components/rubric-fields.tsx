"use client";

import type { FieldErrors, FieldValues, UseFormRegister } from "react-hook-form";
import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input, Textarea } from "@/components/ui/input";
import { challengeMessages } from "@/lib/messages";
import { DEFAULT_RUBRIC, type RubricCriterionDraft } from "@/lib/rubric";

type RubricForm = FieldValues & {
  criteria: RubricCriterionDraft[];
  authorNotes: string;
};

export function RubricFields<T extends RubricForm>({
  fields,
  register,
  errors,
  append,
  remove,
}: {
  fields: { id: string }[];
  register: UseFormRegister<T>;
  errors: FieldErrors<T>;
  append: (value: RubricCriterionDraft) => void;
  remove: (index: number) => void;
}) {
  const criteriaErrors = errors.criteria as FieldErrors<RubricCriterionDraft>[] | undefined;
  return (
    <div className="grid gap-4">
      <p className="text-sm text-muted">{challengeMessages.rubricHint}</p>
      {fields.map((field, index) => (
        <fieldset key={field.id} className="grid gap-3 rounded-md border border-border p-3">
          <legend className="px-1 text-sm font-semibold">
            {challengeMessages.criterion} {index + 1}
          </legend>
          <Field label={`${challengeMessages.criterionKey} ${index + 1}`} error={criteriaErrors?.[index]?.key?.message}>
            <Input {...register(`criteria.${index}.key` as never)} />
          </Field>
          <Field label={`${challengeMessages.criterionName} ${index + 1}`} error={criteriaErrors?.[index]?.name?.message}>
            <Input {...register(`criteria.${index}.name` as never)} />
          </Field>
          <Field label={`${challengeMessages.criterionWeight} ${index + 1}`} error={criteriaErrors?.[index]?.weight?.message}>
            <Input inputMode="decimal" {...register(`criteria.${index}.weight` as never)} />
          </Field>
          <Field label={`${challengeMessages.criterionMax} ${index + 1}`} error={criteriaErrors?.[index]?.maxScore?.message}>
            <Input inputMode="decimal" {...register(`criteria.${index}.maxScore` as never)} />
          </Field>
          <Field
            label={`${challengeMessages.criterionNotes} ${index + 1}`}
            hint={challengeMessages.criterionNotesHint}
            error={criteriaErrors?.[index]?.notes?.message}
          >
            <Textarea {...register(`criteria.${index}.notes` as never)} />
          </Field>
          {fields.length > 1 ? (
            <Button type="button" variant="secondary" onClick={() => remove(index)}>
              {challengeMessages.removeCriterion}
            </Button>
          ) : null}
        </fieldset>
      ))}
      <div>
        <Button type="button" variant="secondary" onClick={() => append({ ...DEFAULT_RUBRIC[0], key: `criterion-${fields.length + 1}`, name: "" })}>
          {challengeMessages.addCriterion}
        </Button>
      </div>
      <Field label={challengeMessages.authorNotes} hint={challengeMessages.authorNotesHint} error={errors.authorNotes?.message as string | undefined}>
        <Textarea {...register("authorNotes" as never)} />
      </Field>
    </div>
  );
}

export function RubricSummary({
  criteria,
  authorNotes,
}: {
  criteria: { key: string; name: string; weight: number; maxScore: number; notes?: string }[];
  authorNotes?: string;
}) {
  if (criteria.length === 0 && !authorNotes) return null;
  return (
    <div className="grid gap-2 text-sm">
      <h3 className="font-semibold">{challengeMessages.rubric}</h3>
      <ul className="grid gap-1">
        {criteria.map((row) => (
          <li key={row.key}>
            {row.name} · {challengeMessages.criterionWeight.toLowerCase()} {row.weight} · {challengeMessages.criterionMax.toLowerCase()} {row.maxScore}
            {row.notes ? ` · ${row.notes}` : ""}
          </li>
        ))}
      </ul>
      {authorNotes ? (
        <p>
          {challengeMessages.authorNotes}: {authorNotes}
        </p>
      ) : null}
    </div>
  );
}

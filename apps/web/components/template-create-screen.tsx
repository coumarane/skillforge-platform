"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardBody } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { notify } from "@/components/ui/toast";
import { api } from "@/lib/api";
import { assessmentMessages } from "@/lib/messages";
import { organizationHref } from "@/lib/navigation";
import { useStaffSession } from "@/lib/session";

const schema = z.object({
  title: z.string().trim().min(1, assessmentMessages.required).max(200),
  durationSeconds: z.string().refine((value) => {
    const parsed = Number(value);
    return Number.isInteger(parsed) && parsed >= 60 && parsed <= 86400;
  }, assessmentMessages.required),
});

type Values = z.infer<typeof schema>;

export function TemplateCreateScreen() {
  const { organization, permissions } = useStaffSession();
  const router = useRouter();
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { title: "", durationSeconds: "3600" },
  });
  const create = useMutation({
    mutationFn: (values: Values) =>
      api<{ id: string }>("/api/v1/assessments", {
        method: "POST",
        body: JSON.stringify({ title: values.title, durationSeconds: Number(values.durationSeconds) }),
      }),
    onSuccess: (created) => {
      notify.success(assessmentMessages.created);
      router.push(organizationHref(organization.slug, `/events/templates/${created.id}`));
    },
    onError: (error) => notify.error(error),
  });

  if (!permissions.has("assessments.write")) {
    return (
      <div className="grid gap-4">
        <PageHeader title={assessmentMessages.createTitle} description={assessmentMessages.readOnly} />
        <Link href={organizationHref(organization.slug, "/events")} className="text-sm text-accent underline">
          {assessmentMessages.back}
        </Link>
      </div>
    );
  }

  return (
    <div className="grid gap-6">
      <PageHeader title={assessmentMessages.createTitle} description={assessmentMessages.createDescription} />
      <Card>
        <CardBody>
          <form className="grid max-w-xl gap-4" onSubmit={form.handleSubmit((values) => create.mutate(values))} noValidate>
            <Field label={assessmentMessages.templateTitle} error={form.formState.errors.title?.message}>
              <Input {...form.register("title")} />
            </Field>
            <Field label={assessmentMessages.duration} error={form.formState.errors.durationSeconds?.message}>
              <Input type="number" min={60} {...form.register("durationSeconds")} />
            </Field>
            <div className="flex flex-wrap gap-3">
              <Button type="submit" pending={create.isPending}>
                {assessmentMessages.save}
              </Button>
              <Link href={organizationHref(organization.slug, "/events")} className="inline-flex h-9 items-center text-sm text-accent underline">
                {assessmentMessages.back}
              </Link>
            </div>
          </form>
        </CardBody>
      </Card>
    </div>
  );
}

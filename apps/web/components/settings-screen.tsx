"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input, Textarea } from "@/components/ui/input";
import { ErrorState, Skeleton } from "@/components/ui/state";
import { Callout } from "@/components/ui/status";
import { notify } from "@/components/ui/toast";
import { ApiError, api } from "@/lib/api";
import { settingsMessages } from "@/lib/messages";
import { useStaffSession } from "@/lib/session";

type OrganizationSettings = {
  id: string;
  name: string;
  region: string;
  retentionDays: number;
  invitationTtlHours: number | null;
  quotas: { members?: number; activeAttempts?: number; workspaceSlots?: number };
  privacyNoticeUrl: string;
  lawfulBasisNote: string;
  version: number;
};

const optionalQuota = z
  .string()
  .trim()
  .refine((value) => value === "" || (/^\d+$/.test(value) && Number(value) <= 1_000_000), settingsMessages.quotaRange);

const settingsSchema = z.object({
  retentionDays: z
    .string()
    .trim()
    .min(1, settingsMessages.required)
    .refine((value) => /^\d+$/.test(value) && Number(value) >= 1 && Number(value) <= 3650, settingsMessages.retentionRange),
  region: z
    .string()
    .trim()
    .min(1, settingsMessages.required)
    .max(64)
    .regex(/^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$/, settingsMessages.regionInvalid),
  invitationTtlHours: z
    .string()
    .trim()
    .refine((value) => value === "" || (/^\d+$/.test(value) && Number(value) >= 1 && Number(value) <= 720), settingsMessages.invitationRange),
  members: optionalQuota,
  activeAttempts: optionalQuota,
  workspaceSlots: optionalQuota,
  privacyNoticeUrl: z
    .string()
    .trim()
    .max(2000)
    .refine((value) => value === "" || /^https?:\/\/\S+$/.test(value), settingsMessages.privacyNoticeInvalid),
  lawfulBasisNote: z
    .string()
    .max(4000)
    .refine((value) => !/[<>]/.test(value), settingsMessages.lawfulBasisInvalid),
});

type SettingsValues = z.infer<typeof settingsSchema>;

function quotaValue(value: number | undefined): string {
  return value === undefined ? "" : String(value);
}

function toValues(settings: OrganizationSettings): SettingsValues {
  return {
    retentionDays: String(settings.retentionDays),
    region: settings.region,
    invitationTtlHours: settings.invitationTtlHours === null ? "" : String(settings.invitationTtlHours),
    members: quotaValue(settings.quotas.members),
    activeAttempts: quotaValue(settings.quotas.activeAttempts),
    workspaceSlots: quotaValue(settings.quotas.workspaceSlots),
    privacyNoticeUrl: settings.privacyNoticeUrl,
    lawfulBasisNote: settings.lawfulBasisNote,
  };
}

function optionalNumber(value: string): number | undefined {
  return value === "" ? undefined : Number(value);
}

export function SettingsScreen() {
  const { organization } = useStaffSession();
  const queryClient = useQueryClient();
  const settingsKey = ["org", organization.slug, "settings"] as const;
  const settings = useQuery({
    queryKey: settingsKey,
    queryFn: () => api<OrganizationSettings>(`/api/v1/organizations/${organization.organizationId}`),
  });
  const form = useForm<SettingsValues>({
    resolver: zodResolver(settingsSchema),
    defaultValues: {
      retentionDays: "180",
      region: "local",
      invitationTtlHours: "",
      members: "",
      activeAttempts: "",
      workspaceSlots: "",
      privacyNoticeUrl: "",
      lawfulBasisNote: "",
    },
  });

  useEffect(() => {
    if (settings.data) form.reset(toValues(settings.data));
  }, [form, settings.data]);

  const save = useMutation({
    mutationFn: (values: SettingsValues) => {
      if (!settings.data) throw new Error("settings are not loaded");
      const quotas = {
        members: optionalNumber(values.members),
        activeAttempts: optionalNumber(values.activeAttempts),
        workspaceSlots: optionalNumber(values.workspaceSlots),
      };
      return api<OrganizationSettings>(`/api/v1/organizations/${organization.organizationId}`, {
        method: "PATCH",
        body: JSON.stringify({
          version: settings.data.version,
          retentionDays: Number(values.retentionDays),
          region: values.region,
          invitationTtlHours: values.invitationTtlHours === "" ? null : Number(values.invitationTtlHours),
          quotas,
          privacyNoticeUrl: values.privacyNoticeUrl,
          lawfulBasisNote: values.lawfulBasisNote,
        }),
      });
    },
    onSuccess: async (updated) => {
      queryClient.setQueryData(settingsKey, updated);
      form.reset(toValues(updated));
      notify.success(settingsMessages.saved);
    },
    onError: async (error) => {
      if (error instanceof ApiError && error.status === 409) {
        notify.error(new Error(settingsMessages.conflict));
        await settings.refetch();
        return;
      }
      notify.error(error);
    },
  });

  if (settings.isPending) {
    return (
      <div aria-busy="true" className="grid gap-3">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-40" />
      </div>
    );
  }
  if (settings.isError || !settings.data) {
    return (
      <ErrorState
        title={settingsMessages.notFound}
        message={settings.error instanceof ApiError ? settings.error.message : undefined}
        correlationId={settings.error instanceof ApiError ? settings.error.correlationId : null}
        onRetry={() => void settings.refetch()}
      />
    );
  }

  return (
    <div className="grid gap-6">
      <PageHeader title={settingsMessages.title} description={settingsMessages.description} />
      <Card>
        <CardHeader title={settings.data.name} description={settingsMessages.brandingDeferred} />
        <CardBody>
          <form className="grid max-w-xl gap-4" onSubmit={form.handleSubmit((values) => save.mutate(values))} noValidate>
            <Field label={settingsMessages.retentionDays} hint={settingsMessages.retentionHint} error={form.formState.errors.retentionDays?.message}>
              <Input inputMode="numeric" {...form.register("retentionDays")} />
            </Field>
            <Field label={settingsMessages.region} hint={settingsMessages.regionHint} error={form.formState.errors.region?.message}>
              <Input {...form.register("region")} />
            </Field>
            <Field
              label={settingsMessages.invitationTtlHours}
              hint={settingsMessages.invitationHint}
              error={form.formState.errors.invitationTtlHours?.message}
            >
              <Input inputMode="numeric" {...form.register("invitationTtlHours")} />
            </Field>
            <Field
              label={settingsMessages.privacyNoticeUrl}
              hint={settingsMessages.privacyNoticeHint}
              error={form.formState.errors.privacyNoticeUrl?.message}
            >
              <Input {...form.register("privacyNoticeUrl")} />
            </Field>
            <Field
              label={settingsMessages.lawfulBasisNote}
              hint={settingsMessages.lawfulBasisHint}
              error={form.formState.errors.lawfulBasisNote?.message}
            >
              <Textarea {...form.register("lawfulBasisNote")} />
            </Field>
            <fieldset className="grid gap-4">
              <legend className="text-sm font-medium text-foreground">{settingsMessages.quotasTitle}</legend>
              <p className="text-xs text-muted">{settingsMessages.quotasDescription}</p>
              <Field label={settingsMessages.quotaMembers} hint={settingsMessages.quotaHint} error={form.formState.errors.members?.message}>
                <Input inputMode="numeric" {...form.register("members")} />
              </Field>
              <Field label={settingsMessages.quotaAttempts} hint={settingsMessages.quotaHint} error={form.formState.errors.activeAttempts?.message}>
                <Input inputMode="numeric" {...form.register("activeAttempts")} />
              </Field>
              <Field label={settingsMessages.quotaWorkspaces} hint={settingsMessages.quotaHint} error={form.formState.errors.workspaceSlots?.message}>
                <Input inputMode="numeric" {...form.register("workspaceSlots")} />
              </Field>
            </fieldset>
            <Button type="submit" pending={save.isPending}>
              {settingsMessages.save}
            </Button>
          </form>
          {save.isSuccess ? (
            <Callout tone="success" title={settingsMessages.saved} className="mt-4">
              {settingsMessages.saved}
            </Callout>
          ) : null}
        </CardBody>
      </Card>
    </div>
  );
}

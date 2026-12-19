"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { DataTable } from "@/components/ui/data-table";
import { Field } from "@/components/ui/field";
import { Input, Select, Textarea } from "@/components/ui/input";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/state";
import { StatusBadge } from "@/components/ui/status";
import { notify } from "@/components/ui/toast";
import { ApiError, api } from "@/lib/api";
import { positionMessages } from "@/lib/messages";
import { organizationHref } from "@/lib/navigation";
import { useStaffSession } from "@/lib/session";

type PositionRow = {
  id: string;
  title: string;
  description: string;
  status: string;
};

const schema = z.object({
  title: z.string().trim().min(1, positionMessages.required).max(200),
  description: z.string().trim().max(4000),
  status: z.enum(["open", "closed"]),
});

type Values = z.infer<typeof schema>;

function statusBadge(status: string) {
  if (status === "closed") return { tone: "warning" as const, label: positionMessages.statusClosed };
  return { tone: "success" as const, label: positionMessages.statusOpen };
}

export function PositionsScreen() {
  const { organization, permissions } = useStaffSession();
  const queryClient = useQueryClient();
  const canWrite = permissions.has("candidates.write");
  const positionsKey = ["org", organization.slug, "positions"] as const;
  const positions = useQuery({
    queryKey: positionsKey,
    queryFn: () => api<{ data: PositionRow[] }>("/api/v1/positions"),
  });
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { title: "", description: "", status: "open" },
  });
  const create = useMutation({
    mutationFn: (values: Values) =>
      api<PositionRow>("/api/v1/positions", {
        method: "POST",
        body: JSON.stringify({ title: values.title, description: values.description, status: values.status }),
      }),
    onSuccess: async () => {
      notify.success(positionMessages.created);
      form.reset({ title: "", description: "", status: "open" });
      await queryClient.invalidateQueries({ queryKey: positionsKey });
    },
    onError: (error) => notify.error(error),
  });

  return (
    <div className="grid gap-6">
      <PageHeader title={positionMessages.title} description={positionMessages.description} />
      <Link href={organizationHref(organization.slug, "/candidates")} className="text-sm text-accent underline">
        {positionMessages.back}
      </Link>
      {positions.isPending ? (
        <div aria-busy="true">
          <Skeleton className="h-10" />
        </div>
      ) : positions.isError || !positions.data ? (
        <ErrorState
          title={positionMessages.notFound}
          message={positions.error instanceof ApiError ? positions.error.message : undefined}
          correlationId={positions.error instanceof ApiError ? positions.error.correlationId : null}
          onRetry={() => void positions.refetch()}
        />
      ) : (
        <DataTable
          caption={positionMessages.title}
          columns={[
            { id: "title", header: positionMessages.columnTitle, cell: (row) => row.title },
            { id: "description", header: positionMessages.columnDescription, cell: (row) => row.description || "—" },
            {
              id: "status",
              header: positionMessages.columnStatus,
              cell: (row) => {
                const status = statusBadge(row.status);
                return <StatusBadge tone={status.tone}>{status.label}</StatusBadge>;
              },
            },
          ]}
          rows={positions.data.data}
          rowKey={(row) => row.id}
          empty={<EmptyState title={positionMessages.empty} description={positionMessages.emptyHint} />}
        />
      )}
      {canWrite ? (
        <Card>
          <CardHeader title={positionMessages.createTitle} description={positionMessages.createDescription} />
          <CardBody>
            <form className="grid max-w-xl gap-4" onSubmit={form.handleSubmit((values) => create.mutate(values))} noValidate>
              <Field label={positionMessages.positionTitle} error={form.formState.errors.title?.message}>
                <Input {...form.register("title")} />
              </Field>
              <Field label={positionMessages.positionDescription} error={form.formState.errors.description?.message}>
                <Textarea {...form.register("description")} />
              </Field>
              <Field label={positionMessages.columnStatus} error={form.formState.errors.status?.message}>
                <Select {...form.register("status")}>
                  <option value="open">{positionMessages.statusOpen}</option>
                  <option value="closed">{positionMessages.statusClosed}</option>
                </Select>
              </Field>
              <div>
                <Button type="submit" pending={create.isPending}>
                  {positionMessages.create}
                </Button>
              </div>
            </form>
          </CardBody>
        </Card>
      ) : null}
    </div>
  );
}

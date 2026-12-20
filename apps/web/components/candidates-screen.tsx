"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { DataTable } from "@/components/ui/data-table";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/state";
import { StatusBadge } from "@/components/ui/status";
import { notify } from "@/components/ui/toast";
import { ApiError, api, idempotencyKeyFor, releaseIdempotencyKey } from "@/lib/api";
import { candidateMessages } from "@/lib/messages";
import { organizationHref } from "@/lib/navigation";
import { useStaffSession } from "@/lib/session";

type CandidateRow = {
  id: string;
  displayName: string | null;
  email: string | null;
  jobPositionId: string | null;
  status: string;
  legalHold: boolean;
};

type PositionRow = { id: string; title: string };

const createSchema = z.object({
  email: z.string().trim().min(3, candidateMessages.required).max(320),
  displayName: z.string().trim().min(1, candidateMessages.required).max(200),
  jobPositionId: z.string(),
});

const editSchema = z.object({
  displayName: z.string().trim().min(1, candidateMessages.required).max(200),
  jobPositionId: z.string(),
});

type CreateValues = z.infer<typeof createSchema>;
type EditValues = z.infer<typeof editSchema>;

async function downloadExport(candidateId: string) {
  const csrf = document.cookie
    .split("; ")
    .find((part) => part.startsWith("sf_csrf="))
    ?.slice("sf_csrf=".length);
  const path = `/api/v1/candidates/${candidateId}:export`;
  const body = "{}";
  const response = await fetch(path, {
    method: "POST",
    credentials: "include",
    headers: {
      "content-type": "application/json",
      "x-csrf-token": decodeURIComponent(csrf || ""),
      "idempotency-key": idempotencyKeyFor("POST", path, body),
    },
    body,
  });
  if (!response.ok) {
    throw new ApiError(`Request failed (${response.status})`, response.status, response.headers.get("x-correlation-id"));
  }
  releaseIdempotencyKey("POST", path, body);
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `candidate-${candidateId}.json`;
  link.click();
  URL.revokeObjectURL(url);
}

function canWithdraw(status: string) {
  return status === "invited" || status === "active";
}

function canArchive(status: string) {
  return status === "active" || status === "withdrawn";
}

function canEdit(status: string) {
  return status !== "deleted" && status !== "deletion_pending";
}

function candidateName(row: CandidateRow) {
  return row.displayName || candidateMessages.unnamed;
}

function positionTitle(positions: PositionRow[], id: string | null) {
  if (!id) return "—";
  return positions.find((position) => position.id === id)?.title ?? id;
}

export function CandidatesScreen() {
  const { organization, permissions } = useStaffSession();
  const queryClient = useQueryClient();
  const canExport = permissions.has("candidates.export");
  const canWrite = permissions.has("candidates.write");
  const canHold = permissions.has("candidates.delete");
  const [editing, setEditing] = useState<CandidateRow | null>(null);
  const candidatesKey = ["org", organization.slug, "candidates"] as const;
  const positionsKey = ["org", organization.slug, "positions"] as const;
  const candidates = useQuery({
    queryKey: candidatesKey,
    queryFn: () => api<{ data: CandidateRow[] }>("/api/v1/candidates"),
  });
  const positions = useQuery({
    queryKey: positionsKey,
    queryFn: () => api<{ data: PositionRow[] }>("/api/v1/positions"),
  });
  const createForm = useForm<CreateValues>({
    resolver: zodResolver(createSchema),
    defaultValues: { email: "", displayName: "", jobPositionId: "" },
  });
  const editForm = useForm<EditValues>({
    resolver: zodResolver(editSchema),
    defaultValues: { displayName: "", jobPositionId: "" },
  });
  const exportOne = useMutation({
    mutationFn: downloadExport,
    onSuccess: () => notify.success(candidateMessages.exported),
  });
  const withdraw = useMutation({
    mutationFn: (id: string) => api(`/api/v1/candidates/${id}:withdraw`, { method: "POST" }),
    onSuccess: async () => {
      notify.success(candidateMessages.withdrawn);
      await queryClient.invalidateQueries({ queryKey: candidatesKey });
    },
    onError: (error) => notify.error(error),
  });
  const archive = useMutation({
    mutationFn: (id: string) => api(`/api/v1/candidates/${id}:archive`, { method: "POST" }),
    onSuccess: async () => {
      notify.success(candidateMessages.archived);
      await queryClient.invalidateQueries({ queryKey: candidatesKey });
    },
    onError: (error) => notify.error(error),
  });
  const hold = useMutation({
    mutationFn: (id: string) => api(`/api/v1/candidates/${id}:hold`, { method: "POST" }),
    onSuccess: async () => {
      notify.success(candidateMessages.held);
      await queryClient.invalidateQueries({ queryKey: candidatesKey });
    },
    onError: (error) => notify.error(error),
  });
  const releaseHold = useMutation({
    mutationFn: (id: string) => api(`/api/v1/candidates/${id}:release-hold`, { method: "POST" }),
    onSuccess: async () => {
      notify.success(candidateMessages.holdReleased);
      await queryClient.invalidateQueries({ queryKey: candidatesKey });
    },
    onError: (error) => notify.error(error),
  });
  const remove = useMutation({
    mutationFn: (id: string) => api(`/api/v1/candidates/${id}:delete`, { method: "POST", body: "{}" }),
    onSuccess: async () => {
      notify.success(candidateMessages.deleteRequested);
      await queryClient.invalidateQueries({ queryKey: candidatesKey });
    },
    onError: async (error) => {
      notify.error(error);
      await queryClient.invalidateQueries({ queryKey: candidatesKey });
    },
  });
  const create = useMutation({
    mutationFn: (values: CreateValues) =>
      api<CandidateRow>("/api/v1/candidates", {
        method: "POST",
        body: JSON.stringify({
          email: values.email,
          displayName: values.displayName,
          jobPositionId: values.jobPositionId || null,
        }),
      }),
    onSuccess: async () => {
      notify.success(candidateMessages.created);
      createForm.reset({ email: "", displayName: "", jobPositionId: "" });
      await queryClient.invalidateQueries({ queryKey: candidatesKey });
    },
    onError: (error) => notify.error(error),
  });
  const update = useMutation({
    mutationFn: (values: EditValues) => {
      if (!editing) throw new Error("missing candidate");
      return api<CandidateRow>(`/api/v1/candidates/${editing.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          displayName: values.displayName,
          jobPositionId: values.jobPositionId || null,
        }),
      });
    },
    onSuccess: async () => {
      notify.success(candidateMessages.updated);
      setEditing(null);
      await queryClient.invalidateQueries({ queryKey: candidatesKey });
    },
    onError: (error) => notify.error(error),
  });

  const positionRows = positions.data?.data ?? [];

  function startEdit(row: CandidateRow) {
    setEditing(row);
    editForm.reset({ displayName: row.displayName ?? "", jobPositionId: row.jobPositionId ?? "" });
  }

  return (
    <div className="grid gap-6">
      <PageHeader title={candidateMessages.title} description={candidateMessages.description} />
      <Link href={organizationHref(organization.slug, "/candidates/positions")} className="text-sm text-accent underline">
        {candidateMessages.positions}
      </Link>
      {candidates.isPending ? (
        <div aria-busy="true">
          <Skeleton className="h-10" />
        </div>
      ) : candidates.isError || !candidates.data ? (
        <ErrorState
          title={candidateMessages.notFound}
          message={candidates.error instanceof ApiError ? candidates.error.message : undefined}
          correlationId={candidates.error instanceof ApiError ? candidates.error.correlationId : null}
          onRetry={() => void candidates.refetch()}
        />
      ) : (
        <DataTable
          caption={candidateMessages.title}
          columns={[
            { id: "name", header: candidateMessages.columnName, cell: (row) => candidateName(row) },
            { id: "email", header: candidateMessages.columnEmail, cell: (row) => row.email || "—" },
            { id: "position", header: candidateMessages.columnPosition, cell: (row) => positionTitle(positionRows, row.jobPositionId) },
            { id: "status", header: candidateMessages.columnStatus, cell: (row) => <StatusBadge>{row.status}</StatusBadge> },
            {
              id: "hold",
              header: candidateMessages.columnHold,
              cell: (row) => (row.legalHold ? candidateMessages.holdOn : candidateMessages.holdOff),
            },
            ...(canWrite || canExport || canHold
              ? [
                  {
                    id: "actions",
                    header: candidateMessages.columnActions,
                    cell: (row: CandidateRow) => (
                      <div className="flex flex-wrap gap-2">
                        {canWrite && canEdit(row.status) ? (
                          <Button type="button" size="sm" variant="secondary" onClick={() => startEdit(row)}>
                            {candidateMessages.edit} {candidateName(row)}
                          </Button>
                        ) : null}
                        {canWrite && canWithdraw(row.status) ? (
                          <ConfirmDialog
                            trigger={
                              <Button type="button" size="sm" variant="secondary">
                                {candidateMessages.withdraw} {candidateName(row)}
                              </Button>
                            }
                            title={candidateMessages.withdrawTitle}
                            description={candidateMessages.withdrawBody}
                            confirmLabel={candidateMessages.withdraw}
                            tone="danger"
                            onConfirm={() => withdraw.mutateAsync(row.id)}
                          />
                        ) : null}
                        {canWrite && canArchive(row.status) ? (
                          <ConfirmDialog
                            trigger={
                              <Button type="button" size="sm" variant="secondary">
                                {candidateMessages.archive} {candidateName(row)}
                              </Button>
                            }
                            title={candidateMessages.archiveTitle}
                            description={candidateMessages.archiveBody}
                            confirmLabel={candidateMessages.archive}
                            tone="danger"
                            onConfirm={() => archive.mutateAsync(row.id)}
                          />
                        ) : null}
                        {canHold && !row.legalHold ? (
                          <ConfirmDialog
                            trigger={
                              <Button type="button" size="sm" variant="secondary">
                                {candidateMessages.hold} {candidateName(row)}
                              </Button>
                            }
                            title={candidateMessages.holdTitle}
                            description={candidateMessages.holdBody}
                            confirmLabel={candidateMessages.hold}
                            onConfirm={() => hold.mutateAsync(row.id)}
                          />
                        ) : null}
                        {canHold && row.legalHold ? (
                          <ConfirmDialog
                            trigger={
                              <Button type="button" size="sm" variant="secondary">
                                {candidateMessages.releaseHold} {candidateName(row)}
                              </Button>
                            }
                            title={candidateMessages.releaseHoldTitle}
                            description={candidateMessages.releaseHoldBody}
                            confirmLabel={candidateMessages.releaseHold}
                            onConfirm={() => releaseHold.mutateAsync(row.id)}
                          />
                        ) : null}
                        {canHold && canEdit(row.status) && !row.legalHold ? (
                          <ConfirmDialog
                            trigger={
                              <Button type="button" size="sm" variant="secondary">
                                {candidateMessages.delete} {candidateName(row)}
                              </Button>
                            }
                            title={candidateMessages.deleteTitle}
                            description={candidateMessages.deleteBody}
                            confirmLabel={candidateMessages.delete}
                            tone="danger"
                            onConfirm={() => remove.mutateAsync(row.id)}
                          />
                        ) : null}
                        {canHold && canEdit(row.status) && row.legalHold ? (
                          <span className="self-center text-xs text-muted">{candidateMessages.deleteHeld}</span>
                        ) : null}
                        {canExport ? (
                          <Button type="button" size="sm" variant="secondary" pending={exportOne.isPending} onClick={() => exportOne.mutate(row.id)}>
                            {candidateMessages.export}
                          </Button>
                        ) : null}
                      </div>
                    ),
                  },
                ]
              : []),
          ]}
          rows={candidates.data.data}
          rowKey={(row) => row.id}
          empty={<EmptyState title={candidateMessages.empty} description={candidateMessages.emptyHint} />}
        />
      )}
      {canWrite ? (
        <Card>
          <CardHeader title={candidateMessages.createTitle} description={candidateMessages.createDescription} />
          <CardBody>
            <form className="grid max-w-xl gap-4" onSubmit={createForm.handleSubmit((values) => create.mutate(values))} noValidate>
              <Field label={candidateMessages.email} error={createForm.formState.errors.email?.message}>
                <Input type="email" autoComplete="email" {...createForm.register("email")} />
              </Field>
              <Field label={candidateMessages.displayName} error={createForm.formState.errors.displayName?.message}>
                <Input {...createForm.register("displayName")} />
              </Field>
              <Field label={candidateMessages.position}>
                <Select {...createForm.register("jobPositionId")}>
                  <option value="">{candidateMessages.noPosition}</option>
                  {positionRows.map((position) => (
                    <option key={position.id} value={position.id}>
                      {position.title}
                    </option>
                  ))}
                </Select>
              </Field>
              <div>
                <Button type="submit" pending={create.isPending}>
                  {candidateMessages.create}
                </Button>
              </div>
            </form>
          </CardBody>
        </Card>
      ) : null}
      {canWrite && editing ? (
        <Card>
          <CardHeader title={candidateMessages.editTitle} description={candidateMessages.editDescription} />
          <CardBody>
            <form className="grid max-w-xl gap-4" onSubmit={editForm.handleSubmit((values) => update.mutate(values))} noValidate>
              <p className="text-sm text-muted">
                {candidateMessages.columnEmail}: {editing.email || "—"}
              </p>
              <Field label={candidateMessages.displayName} error={editForm.formState.errors.displayName?.message}>
                <Input {...editForm.register("displayName")} />
              </Field>
              <Field label={candidateMessages.position}>
                <Select {...editForm.register("jobPositionId")}>
                  <option value="">{candidateMessages.noPosition}</option>
                  {positionRows.map((position) => (
                    <option key={position.id} value={position.id}>
                      {position.title}
                    </option>
                  ))}
                </Select>
              </Field>
              <div className="flex flex-wrap gap-2">
                <Button type="submit" pending={update.isPending}>
                  {candidateMessages.save}
                </Button>
                <Button type="button" variant="secondary" onClick={() => setEditing(null)}>
                  {candidateMessages.cancelEdit}
                </Button>
              </div>
            </form>
          </CardBody>
        </Card>
      ) : null}
      {exportOne.isError ? (
        <ErrorState
          message={exportOne.error instanceof ApiError ? exportOne.error.message : undefined}
          correlationId={exportOne.error instanceof ApiError ? exportOne.error.correlationId : null}
        />
      ) : null}
    </div>
  );
}

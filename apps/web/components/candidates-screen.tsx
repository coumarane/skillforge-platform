"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { DataTable } from "@/components/ui/data-table";
import { ConfirmDialog } from "@/components/ui/dialog";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/state";
import { StatusBadge } from "@/components/ui/status";
import { notify } from "@/components/ui/toast";
import { ApiError, api, idempotencyKeyFor, releaseIdempotencyKey } from "@/lib/api";
import { candidateMessages } from "@/lib/messages";
import { organizationHref } from "@/lib/navigation";
import { useStaffSession } from "@/lib/session";

type CandidateRow = { id: string; displayName: string | null; email: string | null; status: string };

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

function candidateName(row: CandidateRow) {
  return row.displayName || candidateMessages.unnamed;
}

export function CandidatesScreen() {
  const { organization, permissions } = useStaffSession();
  const queryClient = useQueryClient();
  const canExport = permissions.has("candidates.export");
  const canWrite = permissions.has("candidates.write");
  const candidatesKey = ["org", organization.slug, "candidates"] as const;
  const candidates = useQuery({
    queryKey: candidatesKey,
    queryFn: () => api<{ data: CandidateRow[] }>("/api/v1/candidates"),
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
            { id: "status", header: candidateMessages.columnStatus, cell: (row) => <StatusBadge>{row.status}</StatusBadge> },
            ...(canWrite || canExport
              ? [
                  {
                    id: "actions",
                    header: candidateMessages.columnActions,
                    cell: (row: CandidateRow) => (
                      <div className="flex flex-wrap gap-2">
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
      {exportOne.isError ? (
        <ErrorState
          message={exportOne.error instanceof ApiError ? exportOne.error.message : undefined}
          correlationId={exportOne.error instanceof ApiError ? exportOne.error.correlationId : null}
        />
      ) : null}
    </div>
  );
}

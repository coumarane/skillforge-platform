"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { DataTable } from "@/components/ui/data-table";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/state";
import { StatusBadge } from "@/components/ui/status";
import { notify } from "@/components/ui/toast";
import { ApiError, api, idempotencyKeyFor, releaseIdempotencyKey } from "@/lib/api";
import { candidateMessages } from "@/lib/messages";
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

export function CandidatesScreen() {
  const { organization, permissions } = useStaffSession();
  const canExport = permissions.has("candidates.export");
  const candidates = useQuery({
    queryKey: ["org", organization.slug, "candidates"],
    queryFn: () => api<{ data: CandidateRow[] }>("/api/v1/candidates"),
  });
  const exportOne = useMutation({
    mutationFn: downloadExport,
    onSuccess: () => notify.success(candidateMessages.exported),
  });

  return (
    <div className="grid gap-6">
      <PageHeader title={candidateMessages.title} description={candidateMessages.description} />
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
            { id: "name", header: candidateMessages.columnName, cell: (row) => row.displayName || candidateMessages.unnamed },
            { id: "email", header: candidateMessages.columnEmail, cell: (row) => row.email || "—" },
            { id: "status", header: candidateMessages.columnStatus, cell: (row) => <StatusBadge>{row.status}</StatusBadge> },
            ...(canExport
              ? [
                  {
                    id: "export",
                    header: candidateMessages.export,
                    cell: (row: CandidateRow) => (
                      <Button type="button" size="sm" variant="secondary" pending={exportOne.isPending} onClick={() => exportOne.mutate(row.id)}>
                        {candidateMessages.export}
                      </Button>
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

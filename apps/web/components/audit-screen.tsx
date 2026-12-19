"use client";

import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { DataTable } from "@/components/ui/data-table";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/state";
import { Callout } from "@/components/ui/status";
import { notify } from "@/components/ui/toast";
import { ApiError, api } from "@/lib/api";
import { formatDateTime } from "@/lib/dates";
import { auditMessages } from "@/lib/messages";
import { useStaffSession } from "@/lib/session";

type AuditRow = {
  id: string;
  occurredAt: string;
  actor: { userId: string | null; displayName: string | null };
  action: string;
  resourceType: string;
  resourceId: string | null;
};

type VerifyResult = { verified: boolean; checked: number; legacy: number; firstFailure: unknown };

function queryString(filters: { action: string; from: string; to: string }): string {
  const params = new URLSearchParams();
  if (filters.action.trim()) params.set("action", filters.action.trim());
  if (filters.from) params.set("from", new Date(filters.from).toISOString());
  if (filters.to) params.set("to", new Date(filters.to).toISOString());
  const encoded = params.toString();
  return encoded ? `/api/v1/audit-events?${encoded}` : "/api/v1/audit-events";
}

export function AuditScreen() {
  const { organization } = useStaffSession();
  const [draft, setDraft] = useState({ action: "", from: "", to: "" });
  const [filters, setFilters] = useState(draft);
  const events = useQuery({
    queryKey: ["org", organization.slug, "audit-events", filters],
    queryFn: () => api<{ data: AuditRow[] }>(queryString(filters)),
  });
  const verify = useMutation({
    mutationFn: () => api<VerifyResult>("/api/v1/audit-events:verify", { method: "POST", body: "{}" }),
    onSuccess: (result) => {
      notify.success(result.verified ? auditMessages.verified : auditMessages.verifyFailed);
    },
  });

  return (
    <div className="grid gap-6">
      <PageHeader
        title={auditMessages.title}
        description={auditMessages.description}
        actions={
          <Button type="button" variant="secondary" pending={verify.isPending} onClick={() => verify.mutate()}>
            {auditMessages.verify}
          </Button>
        }
      />
      <form
        className="grid gap-3 md:grid-cols-4"
        onSubmit={(event) => {
          event.preventDefault();
          setFilters(draft);
        }}
      >
        <Field label={auditMessages.action}>
          <Input value={draft.action} onChange={(event) => setDraft((current) => ({ ...current, action: event.target.value }))} />
        </Field>
        <Field label={auditMessages.from}>
          <Input type="datetime-local" value={draft.from} onChange={(event) => setDraft((current) => ({ ...current, from: event.target.value }))} />
        </Field>
        <Field label={auditMessages.to}>
          <Input type="datetime-local" value={draft.to} onChange={(event) => setDraft((current) => ({ ...current, to: event.target.value }))} />
        </Field>
        <div className="flex items-end">
          <Button type="submit">{auditMessages.apply}</Button>
        </div>
      </form>
      {verify.data && !verify.data.verified ? <Callout tone="danger" title={auditMessages.verifyFailed} /> : null}
      {events.isPending ? (
        <div aria-busy="true">
          <Skeleton className="h-10" />
        </div>
      ) : events.isError || !events.data ? (
        <ErrorState
          title={auditMessages.notFound}
          message={events.error instanceof ApiError ? events.error.message : undefined}
          correlationId={events.error instanceof ApiError ? events.error.correlationId : null}
          onRetry={() => void events.refetch()}
        />
      ) : (
        <DataTable
          caption={auditMessages.title}
          columns={[
            { id: "time", header: auditMessages.columnTime, cell: (row) => formatDateTime(row.occurredAt) },
            { id: "actor", header: auditMessages.columnActor, cell: (row) => row.actor.displayName || auditMessages.system },
            { id: "action", header: auditMessages.columnAction, cell: (row) => row.action },
            {
              id: "resource",
              header: auditMessages.columnResource,
              cell: (row) => (row.resourceId ? `${row.resourceType} ${row.resourceId}` : row.resourceType),
            },
          ]}
          rows={events.data.data}
          rowKey={(row) => row.id}
          empty={<EmptyState title={auditMessages.empty} description={auditMessages.emptyHint} />}
        />
      )}
    </div>
  );
}

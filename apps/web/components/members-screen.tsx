"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { z } from "zod";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { DataTable } from "@/components/ui/data-table";
import { ConfirmDialog, Dialog, DialogContent, DialogDescription, DialogFooter, DialogTitle } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Checkbox, Input, Select } from "@/components/ui/input";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/state";
import { Callout, StatusBadge } from "@/components/ui/status";
import { notify } from "@/components/ui/toast";
import { ApiError, api } from "@/lib/api";
import { formatDateTime } from "@/lib/dates";
import { membersMessages, STAFF_ROLE_KEYS, type StaffRoleKey } from "@/lib/messages";
import { roleName, useStaffSession } from "@/lib/session";

type Member = {
  id: string;
  userId: string;
  displayName: string;
  email?: string;
  roles: string[];
  status: string;
  joinedAt: string;
};

type Invitation = {
  id: string;
  email: string;
  roles: string[];
  invitedBy: string;
  expiresAt: string;
  status: string;
};

type Page<T> = { data: T[]; page: { nextCursor: string | null; limit: number } };

type CreatedInvitation = {
  id: string;
  email: string;
  roles: string[];
  expiresAt: string;
  acceptUrl: string;
};

const inviteSchema = z.object({
  email: z.string().trim().min(3, membersMessages.emailRequired).max(320).email(membersMessages.emailInvalid),
  displayName: z.string().trim().max(200),
  roles: z.array(z.enum(STAFF_ROLE_KEYS)).min(1, membersMessages.rolesRequired),
});

type InviteValues = z.infer<typeof inviteSchema>;

const rolesSchema = z.object({
  roles: z.array(z.enum(STAFF_ROLE_KEYS)).min(1, membersMessages.rolesRequired),
});

function memberStatus(status: string) {
  if (status === "suspended") return { tone: "warning" as const, label: membersMessages.statusSuspended };
  return { tone: "success" as const, label: membersMessages.statusActive };
}

function invitationStatus(status: string) {
  if (status === "used") return { tone: "success" as const, label: membersMessages.statusUsed };
  if (status === "revoked") return { tone: "danger" as const, label: membersMessages.statusRevoked };
  if (status === "expired") return { tone: "warning" as const, label: membersMessages.statusExpired };
  return { tone: "info" as const, label: membersMessages.statusPending };
}

function RoleChecks({
  value,
  onChange,
  labelledBy,
}: {
  value: StaffRoleKey[];
  onChange: (roles: StaffRoleKey[]) => void;
  labelledBy: string;
}) {
  return (
    <fieldset className="grid gap-2" aria-labelledby={labelledBy}>
      <legend id={labelledBy} className="text-sm font-medium text-foreground">
        {membersMessages.roles}
      </legend>
      <p className="text-xs text-muted">{membersMessages.rolesHint}</p>
      {STAFF_ROLE_KEYS.map((role) => {
        const checked = value.includes(role);
        return (
          <label key={role} className="flex items-center gap-2 text-sm">
            <Checkbox
              checked={checked}
              onChange={() => onChange(checked ? value.filter((item) => item !== role) : [...value, role])}
            />
            {roleName(role)}
          </label>
        );
      })}
    </fieldset>
  );
}

export function MembersScreen() {
  const { me, organization } = useStaffSession();
  const queryClient = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("");
  const [created, setCreated] = useState<CreatedInvitation | null>(null);
  const [editing, setEditing] = useState<Member | null>(null);

  const membersKey = ["org", organization.slug, "members", statusFilter] as const;
  const invitationsKey = ["org", organization.slug, "member-invitations"] as const;

  const membersQuery = useQuery({
    queryKey: membersKey,
    queryFn: () => api<Page<Member>>(`/api/v1/members${statusFilter ? `?status=${encodeURIComponent(statusFilter)}` : ""}`),
  });
  const invitationsQuery = useQuery({
    queryKey: invitationsKey,
    queryFn: () => api<Page<Invitation>>("/api/v1/member-invitations"),
  });

  const inviteForm = useForm<InviteValues>({
    resolver: zodResolver(inviteSchema),
    defaultValues: { email: "", displayName: "", roles: ["recruiter"] },
  });
  const rolesForm = useForm<{ roles: StaffRoleKey[] }>({
    resolver: zodResolver(rolesSchema),
    defaultValues: { roles: ["recruiter"] },
  });

  async function refresh() {
    await Promise.all([
      queryClient.invalidateQueries({ queryKey: ["org", organization.slug, "members"] }),
      queryClient.invalidateQueries({ queryKey: invitationsKey }),
    ]);
  }

  const invite = useMutation({
    mutationFn: (values: InviteValues) =>
      api<CreatedInvitation>("/api/v1/member-invitations", {
        method: "POST",
        body: JSON.stringify({
          email: values.email,
          displayName: values.displayName || undefined,
          roles: values.roles,
        }),
      }),
    onSuccess: async (body) => {
      setCreated(body);
      inviteForm.reset({ email: "", displayName: "", roles: ["recruiter"] });
      notify.success(membersMessages.invitationSent);
      await refresh();
    },
    onError: (error) => notify.error(error),
  });

  const saveRoles = useMutation({
    mutationFn: ({ id, roles }: { id: string; roles: StaffRoleKey[] }) =>
      api<Member>(`/api/v1/members/${id}/roles`, { method: "PUT", body: JSON.stringify({ roles }) }),
    onSuccess: async () => {
      setEditing(null);
      notify.success(membersMessages.rolesSaved);
      await refresh();
    },
    onError: (error) => notify.error(error),
  });

  const suspend = useMutation({
    mutationFn: (id: string) => api<Member>(`/api/v1/members/${id}:suspend`, { method: "POST", body: JSON.stringify({}) }),
    onSuccess: async () => {
      notify.success(membersMessages.memberSuspended);
      await refresh();
    },
    onError: (error) => notify.error(error),
  });

  const reactivate = useMutation({
    mutationFn: (id: string) => api<Member>(`/api/v1/members/${id}:reactivate`, { method: "POST" }),
    onSuccess: async () => {
      notify.success(membersMessages.memberReactivated);
      await refresh();
    },
    onError: (error) => notify.error(error),
  });

  const remove = useMutation({
    mutationFn: (id: string) => api<void>(`/api/v1/members/${id}`, { method: "DELETE" }),
    onSuccess: async () => {
      notify.success(membersMessages.memberRemoved);
      await refresh();
    },
    onError: (error) => notify.error(error),
  });

  const revoke = useMutation({
    mutationFn: (id: string) => api<void>(`/api/v1/member-invitations/${id}:revoke`, { method: "POST" }),
    onSuccess: async () => {
      notify.success(membersMessages.invitationRevoked);
      await refresh();
    },
    onError: (error) => notify.error(error),
  });

  const members = membersQuery.data?.data ?? [];
  const invitations = invitationsQuery.data?.data ?? [];

  const memberColumns = useMemo(
    () => [
      {
        id: "name",
        header: membersMessages.columnName,
        cell: (row: Member) => (
          <span>
            {row.displayName}
            {row.userId === me.userId ? <span className="ml-2 text-xs text-muted">{membersMessages.you}</span> : null}
          </span>
        ),
      },
      { id: "email", header: membersMessages.columnEmail, cell: (row: Member) => row.email ?? "—" },
      { id: "roles", header: membersMessages.columnRoles, cell: (row: Member) => row.roles.map(roleName).join(", ") },
      {
        id: "status",
        header: membersMessages.columnStatus,
        cell: (row: Member) => {
          const status = memberStatus(row.status);
          return <StatusBadge tone={status.tone}>{status.label}</StatusBadge>;
        },
      },
      { id: "joined", header: membersMessages.columnJoined, cell: (row: Member) => formatDateTime(row.joinedAt) },
      {
        id: "actions",
        header: membersMessages.columnActions,
        cell: (row: Member) => {
          const self = row.userId === me.userId;
          return (
            <div className="flex flex-wrap gap-2">
              <Button
                size="sm"
                variant="secondary"
                onClick={() => {
                  setEditing(row);
                  rolesForm.reset({ roles: row.roles.filter((role): role is StaffRoleKey => STAFF_ROLE_KEYS.includes(role as StaffRoleKey)) });
                }}
              >
                {membersMessages.changeRoles}
              </Button>
              {self ? null : row.status === "suspended" ? (
                <Button size="sm" variant="secondary" pending={reactivate.isPending} onClick={() => void reactivate.mutateAsync(row.id)}>
                  {membersMessages.reactivate}
                </Button>
              ) : (
                <ConfirmDialog
                  trigger={
                    <Button size="sm" variant="secondary">
                      {membersMessages.suspend} {row.displayName}
                    </Button>
                  }
                  title={membersMessages.suspendTitle}
                  description={membersMessages.suspendBody}
                  confirmLabel={membersMessages.suspend}
                  tone="danger"
                  onConfirm={() => suspend.mutateAsync(row.id)}
                />
              )}
              {self ? null : (
                <ConfirmDialog
                  trigger={
                    <Button size="sm" variant="danger">
                      {membersMessages.remove} {row.displayName}
                    </Button>
                  }
                  title={membersMessages.removeTitle}
                  description={membersMessages.removeBody}
                  confirmLabel={membersMessages.remove}
                  tone="danger"
                  onConfirm={() => remove.mutateAsync(row.id)}
                />
              )}
            </div>
          );
        },
      },
    ],
    [me.userId, reactivate, remove, rolesForm, suspend],
  );

  const invitationColumns = useMemo(
    () => [
      { id: "email", header: membersMessages.columnEmail, cell: (row: Invitation) => row.email },
      { id: "roles", header: membersMessages.columnRoles, cell: (row: Invitation) => row.roles.map(roleName).join(", ") },
      {
        id: "status",
        header: membersMessages.columnStatus,
        cell: (row: Invitation) => {
          const status = invitationStatus(row.status);
          return <StatusBadge tone={status.tone}>{status.label}</StatusBadge>;
        },
      },
      { id: "expires", header: membersMessages.columnExpires, cell: (row: Invitation) => formatDateTime(row.expiresAt) },
      {
        id: "actions",
        header: membersMessages.columnActions,
        cell: (row: Invitation) =>
          row.status === "pending" ? (
            <ConfirmDialog
              trigger={
                <Button size="sm" variant="secondary">
                  {membersMessages.revoke} {row.email}
                </Button>
              }
              title={membersMessages.revokeTitle}
              description={membersMessages.revokeBody}
              confirmLabel={membersMessages.revoke}
              tone="danger"
              onConfirm={() => revoke.mutateAsync(row.id)}
            />
          ) : (
            "—"
          ),
      },
    ],
    [revoke],
  );

  return (
    <div className="grid gap-8">
      <PageHeader title={membersMessages.title} description={membersMessages.description} />

      <Card>
        <CardHeader title={membersMessages.inviteTitle} description={membersMessages.inviteDescription} titleId="invite-heading" />
        <CardBody>
          <form
            className="grid gap-4"
            onSubmit={inviteForm.handleSubmit((values) => invite.mutateAsync(values))}
            noValidate
          >
            <Field label={membersMessages.email} error={inviteForm.formState.errors.email?.message}>
              <Input type="email" autoComplete="email" {...inviteForm.register("email")} />
            </Field>
            <Field label={membersMessages.displayName} hint={membersMessages.displayNameHint} error={inviteForm.formState.errors.displayName?.message}>
              <Input autoComplete="name" {...inviteForm.register("displayName")} />
            </Field>
            <Controller
              control={inviteForm.control}
              name="roles"
              render={({ field, fieldState }) => (
                <div>
                  <RoleChecks value={field.value} onChange={field.onChange} labelledBy="invite-roles" />
                  {fieldState.error ? <p className="mt-1 text-xs font-medium text-danger">Error: {fieldState.error.message}</p> : null}
                </div>
              )}
            />
            <div>
              <Button type="submit" pending={invite.isPending}>
                {membersMessages.invite}
              </Button>
            </div>
          </form>
          {created ? (
            <Callout tone="success" title={membersMessages.acceptLinkTitle} className="mt-4">
              <p>{membersMessages.acceptLinkBody}</p>
              <p className="mt-2 font-mono text-xs break-all">{created.acceptUrl}</p>
              <Button
                className="mt-3"
                size="sm"
                variant="secondary"
                onClick={() => {
                  void navigator.clipboard.writeText(created.acceptUrl).then(
                    () => notify.success(membersMessages.copied),
                    () => notify.error(new Error("The accept link could not be copied")),
                  );
                }}
              >
                {membersMessages.copyLink}
              </Button>
            </Callout>
          ) : null}
        </CardBody>
      </Card>

      <section aria-labelledby="members-heading" className="grid gap-4">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div>
            <h2 id="members-heading" className="text-base font-semibold">
              {membersMessages.membersTitle}
            </h2>
            <p className="mt-1 text-sm text-muted">{membersMessages.membersDescription}</p>
          </div>
          <label className="grid gap-1 text-sm">
            <span className="font-medium">{membersMessages.filterStatus}</span>
            <Select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}>
              <option value="">{membersMessages.filterAll}</option>
              <option value="active">{membersMessages.filterActive}</option>
              <option value="suspended">{membersMessages.filterSuspended}</option>
            </Select>
          </label>
        </div>
        {membersQuery.isPending ? (
          <div aria-busy="true" className="grid gap-2">
            <Skeleton className="h-10" />
            <Skeleton className="h-10" />
          </div>
        ) : null}
        {membersQuery.isError ? (
          <ErrorState
            title={membersMessages.loadMembersError}
            message={membersQuery.error instanceof Error ? membersQuery.error.message : undefined}
            correlationId={membersQuery.error instanceof ApiError ? membersQuery.error.correlationId : null}
            onRetry={() => void membersQuery.refetch()}
          />
        ) : null}
        {membersQuery.isSuccess ? (
          <DataTable
            caption={membersMessages.membersTitle}
            columns={memberColumns}
            rows={members}
            rowKey={(row) => row.id}
            empty={<EmptyState title={membersMessages.emptyMembers} description={membersMessages.emptyMembersBody} />}
          />
        ) : null}
      </section>

      <section aria-labelledby="invitations-heading" className="grid gap-4">
        <div>
          <h2 id="invitations-heading" className="text-base font-semibold">
            {membersMessages.invitationsTitle}
          </h2>
          <p className="mt-1 text-sm text-muted">{membersMessages.invitationsDescription}</p>
        </div>
        {invitationsQuery.isPending ? (
          <div aria-busy="true" className="grid gap-2">
            <Skeleton className="h-10" />
          </div>
        ) : null}
        {invitationsQuery.isError ? (
          <ErrorState
            title={membersMessages.loadInvitationsError}
            message={invitationsQuery.error instanceof Error ? invitationsQuery.error.message : undefined}
            correlationId={invitationsQuery.error instanceof ApiError ? invitationsQuery.error.correlationId : null}
            onRetry={() => void invitationsQuery.refetch()}
          />
        ) : null}
        {invitationsQuery.isSuccess ? (
          <DataTable
            caption={membersMessages.invitationsTitle}
            columns={invitationColumns}
            rows={invitations}
            rowKey={(row) => row.id}
            empty={<EmptyState title={membersMessages.emptyInvitations} description={membersMessages.emptyInvitationsBody} />}
          />
        ) : null}
      </section>

      <Dialog open={editing !== null} onOpenChange={(open) => !open && setEditing(null)}>
        <DialogContent>
          <DialogTitle>{membersMessages.changeRoles}</DialogTitle>
          <DialogDescription>{editing ? editing.displayName : membersMessages.rolesHint}</DialogDescription>
          <form
            className="grid gap-4"
            onSubmit={rolesForm.handleSubmit((values) => {
              if (!editing) return;
              return saveRoles.mutateAsync({ id: editing.id, roles: values.roles });
            })}
          >
            <Controller
              control={rolesForm.control}
              name="roles"
              render={({ field, fieldState }) => (
                <div>
                  <RoleChecks value={field.value} onChange={field.onChange} labelledBy="edit-roles" />
                  {fieldState.error ? <p className="mt-1 text-xs font-medium text-danger">Error: {fieldState.error.message}</p> : null}
                </div>
              )}
            />
            <DialogFooter>
              <Button type="button" variant="secondary" onClick={() => setEditing(null)}>
                {membersMessages.cancel}
              </Button>
              <Button type="submit" pending={saveRoles.isPending}>
                {membersMessages.saveRoles}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}

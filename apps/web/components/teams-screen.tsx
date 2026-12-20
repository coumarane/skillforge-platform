"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";
import { PageHeader } from "@/components/page-header";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { DataTable } from "@/components/ui/data-table";
import { Field } from "@/components/ui/field";
import { Input, Select } from "@/components/ui/input";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/state";
import { StatusBadge } from "@/components/ui/status";
import { notify } from "@/components/ui/toast";
import { ApiError, api } from "@/lib/api";
import { teamsMessages } from "@/lib/messages";
import { useStaffSession } from "@/lib/session";

type TeamSummary = {
  id: string;
  name: string;
  createdAt: string;
  updatedAt: string;
};

type TeamMember = {
  membershipId: string;
  userId: string;
  displayName: string;
  status: string;
};

type TeamDetail = TeamSummary & { members: TeamMember[] };

type StaffMember = {
  id: string;
  displayName: string;
  status: string;
};

type Page<T> = { data: T[]; page: { nextCursor: string | null; limit: number } };

const createSchema = z.object({
  name: z.string().trim().min(1, teamsMessages.nameRequired).max(200),
});

const addSchema = z.object({
  membershipId: z.string().min(1, teamsMessages.memberRequired),
});

type CreateValues = z.infer<typeof createSchema>;
type AddValues = z.infer<typeof addSchema>;

function memberTone(status: string) {
  if (status === "suspended") return { tone: "warning" as const, label: teamsMessages.statusSuspended };
  return { tone: "success" as const, label: teamsMessages.statusActive };
}

export function TeamsScreen() {
  const { organization } = useStaffSession();
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const teamsKey = ["org", organization.slug, "teams"] as const;
  const membersKey = ["org", organization.slug, "members", "active"] as const;
  const teamKey = ["org", organization.slug, "teams", selectedId] as const;

  const teamsQuery = useQuery({
    queryKey: teamsKey,
    queryFn: () => api<Page<TeamSummary>>("/api/v1/teams"),
  });
  const staffQuery = useQuery({
    queryKey: membersKey,
    queryFn: () => api<Page<StaffMember>>("/api/v1/members?status=active"),
  });
  const teamQuery = useQuery({
    queryKey: teamKey,
    queryFn: () => api<TeamDetail>(`/api/v1/teams/${selectedId}`),
    enabled: selectedId !== null,
  });

  const createForm = useForm<CreateValues>({
    resolver: zodResolver(createSchema),
    defaultValues: { name: "" },
  });
  const addForm = useForm<AddValues>({
    resolver: zodResolver(addSchema),
    defaultValues: { membershipId: "" },
  });

  const teams = teamsQuery.data?.data ?? [];

  useEffect(() => {
    if (selectedId && teams.some((team) => team.id === selectedId)) return;
    setSelectedId(teams[0]?.id ?? null);
  }, [selectedId, teams]);

  const createTeam = useMutation({
    mutationFn: (values: CreateValues) =>
      api<TeamDetail>("/api/v1/teams", { method: "POST", body: JSON.stringify({ name: values.name }) }),
    onSuccess: async (created) => {
      notify.success(teamsMessages.created);
      createForm.reset({ name: "" });
      setSelectedId(created.id);
      await queryClient.invalidateQueries({ queryKey: teamsKey });
      queryClient.setQueryData(["org", organization.slug, "teams", created.id], created);
    },
    onError: (error) => notify.error(error),
  });

  const addMember = useMutation({
    mutationFn: (values: AddValues) => {
      if (!selectedId) throw new Error("no team selected");
      return api<TeamDetail>(`/api/v1/teams/${selectedId}/members`, {
        method: "POST",
        body: JSON.stringify({ membershipId: values.membershipId }),
      });
    },
    onSuccess: async (updated) => {
      notify.success(teamsMessages.memberAdded);
      addForm.reset({ membershipId: "" });
      queryClient.setQueryData(teamKey, updated);
      await queryClient.invalidateQueries({ queryKey: teamsKey });
    },
    onError: (error) => notify.error(error),
  });

  const onTeam = useMemo(() => new Set((teamQuery.data?.members ?? []).map((member) => member.membershipId)), [teamQuery.data]);
  const available = (staffQuery.data?.data ?? []).filter((member) => member.status === "active" && !onTeam.has(member.id));

  const teamColumns = useMemo(
    () => [
      { id: "name", header: teamsMessages.columnName, cell: (row: TeamSummary) => row.name },
    ],
    [],
  );
  const memberColumns = useMemo(
    () => [
      { id: "name", header: teamsMessages.columnMember, cell: (row: TeamMember) => row.displayName },
      {
        id: "status",
        header: teamsMessages.columnStatus,
        cell: (row: TeamMember) => {
          const status = memberTone(row.status);
          return <StatusBadge tone={status.tone}>{status.label}</StatusBadge>;
        },
      },
    ],
    [],
  );

  if (teamsQuery.isPending || staffQuery.isPending) {
    return (
      <div aria-busy="true" className="grid gap-3">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-40" />
      </div>
    );
  }
  if (teamsQuery.isError || staffQuery.isError) {
    const error = teamsQuery.error ?? staffQuery.error;
    return (
      <ErrorState
        title={teamsMessages.loadError}
        message={error instanceof ApiError ? error.message : undefined}
        correlationId={error instanceof ApiError ? error.correlationId : null}
        onRetry={() => {
          void teamsQuery.refetch();
          void staffQuery.refetch();
        }}
      />
    );
  }

  return (
    <div className="grid gap-6">
      <PageHeader title={teamsMessages.title} description={teamsMessages.description} />

      <Card>
        <CardHeader title={teamsMessages.createTitle} description={teamsMessages.createDescription} />
        <CardBody>
          <form className="grid max-w-xl gap-4" onSubmit={createForm.handleSubmit((values) => createTeam.mutate(values))} noValidate>
            <Field label={teamsMessages.name} error={createForm.formState.errors.name?.message}>
              <Input {...createForm.register("name")} />
            </Field>
            <Button type="submit" pending={createTeam.isPending}>
              {teamsMessages.create}
            </Button>
          </form>
        </CardBody>
      </Card>

      <Card>
        <CardHeader title={teamsMessages.listTitle} description={teamsMessages.listDescription} />
        <CardBody>
          <DataTable
            caption={teamsMessages.listTitle}
            columns={teamColumns}
            rows={teams}
            rowKey={(row) => row.id}
            onRowActivate={(row) => setSelectedId(row.id)}
            rowLabel={(row) => `${teamsMessages.open} ${row.name}`}
            empty={<EmptyState title={teamsMessages.emptyTeams} description={teamsMessages.emptyTeamsBody} />}
          />
        </CardBody>
      </Card>

      {selectedId ? (
        <Card>
          <CardHeader
            title={teamQuery.data?.name ?? teamsMessages.membersTitle}
            description={teamsMessages.membersDescription}
          />
          <CardBody className="grid gap-6">
            {teamQuery.isPending ? (
              <Skeleton className="h-24" />
            ) : teamQuery.isError || !teamQuery.data ? (
              <ErrorState
                title={teamsMessages.loadTeamError}
                message={teamQuery.error instanceof ApiError ? teamQuery.error.message : undefined}
                correlationId={teamQuery.error instanceof ApiError ? teamQuery.error.correlationId : null}
                onRetry={() => void teamQuery.refetch()}
              />
            ) : (
              <>
                <DataTable
                  caption={teamsMessages.membersTitle}
                  columns={memberColumns}
                  rows={teamQuery.data.members}
                  rowKey={(row) => row.membershipId}
                  empty={<EmptyState title={teamsMessages.emptyMembers} description={teamsMessages.emptyMembersBody} />}
                />
                <form className="grid max-w-xl gap-4" onSubmit={addForm.handleSubmit((values) => addMember.mutate(values))} noValidate>
                  <Field label={teamsMessages.addMember} hint={teamsMessages.addMemberHint} error={addForm.formState.errors.membershipId?.message}>
                    <Select {...addForm.register("membershipId")}>
                      <option value="">{teamsMessages.chooseMember}</option>
                      {available.map((member) => (
                        <option key={member.id} value={member.id}>
                          {member.displayName}
                        </option>
                      ))}
                    </Select>
                  </Field>
                  <Button type="submit" pending={addMember.isPending} disabled={available.length === 0}>
                    {teamsMessages.add}
                  </Button>
                </form>
              </>
            )}
          </CardBody>
        </Card>
      ) : null}
    </div>
  );
}

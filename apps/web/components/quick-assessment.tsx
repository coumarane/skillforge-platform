"use client";

import { FormEvent, useState } from "react";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/dialog";
import { Field } from "@/components/ui/field";
import { Input, Select, Textarea } from "@/components/ui/input";
import { EmptyState } from "@/components/ui/state";
import { StatusBadge } from "@/components/ui/status";
import { notify } from "@/components/ui/toast";
import { api } from "@/lib/api";

/** Every permission the four steps need. The overview shows the workflow only to a role that holds all of them. */
export const QUICK_ASSESSMENT_PERMISSIONS = [
  "challenges.write",
  "challenges.publish",
  "assessments.schedule",
  "assessments.invite",
  "reports.publish",
] as const;

function Step({ done, locked, doneLabel }: { done: boolean; locked?: boolean; doneLabel: string }) {
  if (done) return <StatusBadge tone="success">{doneLabel}</StatusBadge>;
  if (locked) return <StatusBadge>Waiting for previous step</StatusBadge>;
  return <StatusBadge tone="info">Ready</StatusBadge>;
}

function Mono({ children }: { children: React.ReactNode }) {
  return <code className="rounded bg-surface-muted px-1.5 py-0.5 font-mono text-xs break-all">{children}</code>;
}

/**
 * Create a question, schedule it, send one invitation, and publish the report: the Phase 1 path end to end,
 * until the challenge, event and report screens replace it.
 */
export function QuickAssessment() {
  const [busy, setBusy] = useState<string | null>(null);
  const [versionId, setVersionId] = useState("");
  const [eventId, setEventId] = useState("");
  const [inviteUrl, setInviteUrl] = useState("");
  const [attemptId, setAttemptId] = useState("");
  const [report, setReport] = useState("");

  async function run(name: string, action: () => Promise<void>) {
    setBusy(name);
    try {
      await action();
    } catch (caught) {
      notify.error(caught);
      throw caught;
    } finally {
      setBusy(null);
    }
  }

  function submitWith(name: string, action: (data: FormData) => Promise<void>) {
    return (event: FormEvent<HTMLFormElement>) => {
      event.preventDefault();
      const data = new FormData(event.currentTarget);
      run(name, () => action(data)).catch(() => undefined);
    };
  }

  const publishChallenge = submitWith("challenge", async (data) => {
    const created = await api<{ versionId: string }>("/api/v1/challenges", {
      method: "POST",
      body: JSON.stringify({
        slug: String(data.get("slug")),
        type: "single_choice",
        title: String(data.get("title")),
        instructionsMarkdown: String(data.get("instructions")),
        difficulty: "beginner",
        options: [
          { id: "a", markdown: String(data.get("optionA")) },
          { id: "b", markdown: String(data.get("optionB")) },
        ],
        correctOptionIds: [String(data.get("correct"))],
      }),
    });
    await api(`/api/v1/challenge-versions/${created.versionId}:publish`, { method: "POST" });
    setVersionId(created.versionId);
    notify.success("Question published");
  });

  const schedule = submitWith("event", async (data) => {
    const start = new Date(Date.now() - 5 * 60 * 1000).toISOString();
    const end = new Date(Date.now() + 2 * 60 * 60 * 1000).toISOString();
    const created = await api<{ eventId: string }>("/api/v1/events", {
      method: "POST",
      body: JSON.stringify({
        challengeVersionId: versionId,
        title: String(data.get("title")),
        durationSeconds: 1800,
        windowStart: start,
        windowEnd: end,
      }),
    });
    setEventId(created.eventId);
    notify.success("Event scheduled");
  });

  const invite = submitWith("invite", async (data) => {
    const created = await api<{ token: string }>("/api/v1/invitations", {
      method: "POST",
      body: JSON.stringify({ eventId, email: String(data.get("email")), displayName: String(data.get("name")) }),
    });
    setInviteUrl(`${window.location.origin}/exam/invite?token=${created.token}`);
    notify.success("Invitation created");
  });

  async function publishReport() {
    await run("report", async () => {
      await api(`/api/v1/attempts/${attemptId}/report:publish`, { method: "POST" });
      const published = await api<Record<string, unknown>>(`/api/v1/attempts/${attemptId}/report`);
      setReport(JSON.stringify(published, null, 2));
      notify.success("Report published");
    });
  }

  return (
    <div className="grid gap-6">
      <Card aria-labelledby="step-question">
        <CardHeader titleId="step-question" title="1. Question" description="A single-choice item, published as an immutable version." actions={<Step done={!!versionId} doneLabel="Published" />} />
        <CardBody>
          <form onSubmit={publishChallenge} className="grid gap-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Slug" hint="Unique within the organization.">
                <Input name="slug" required defaultValue={`pk-${Date.now()}`} className="font-mono" />
              </Field>
              <Field label="Title">
                <Input name="title" required defaultValue="NULL in a primary key" />
              </Field>
            </div>
            <Field label="Instructions">
              <Textarea name="instructions" required defaultValue="Choose the correct statement." />
            </Field>
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label="Option A">
                <Input name="optionA" required defaultValue="A primary key cannot be null." />
              </Field>
              <Field label="Option B">
                <Input name="optionB" required defaultValue="A primary key may be null." />
              </Field>
            </div>
            <Field label="Correct answer" hint="Never shown to candidates.">
              <Select name="correct" defaultValue="a">
                <option value="a">Option A</option>
                <option value="b">Option B</option>
              </Select>
            </Field>
            <div className="flex flex-wrap items-center gap-3">
              <Button type="submit" pending={busy === "challenge"}>
                Publish question
              </Button>
              {versionId ? (
                <p className="text-sm text-muted">
                  Version <Mono>{versionId}</Mono>
                </p>
              ) : null}
            </div>
          </form>
        </CardBody>
      </Card>

      <Card aria-labelledby="step-event">
        <CardHeader titleId="step-event" title="2. Event" description="A 30-minute assessment, open for the next two hours." actions={<Step done={!!eventId} locked={!versionId} doneLabel="Scheduled" />} />
        <CardBody>
          <form onSubmit={schedule} className="flex flex-wrap items-end gap-3">
            <Field label="Event title" className="min-w-48 flex-1">
              <Input name="title" required defaultValue="SQL screen" />
            </Field>
            <Button type="submit" disabled={!versionId} pending={busy === "event"}>
              Schedule
            </Button>
          </form>
          {eventId ? (
            <p className="mt-3 text-sm text-muted">
              Event <Mono>{eventId}</Mono>
            </p>
          ) : null}
        </CardBody>
      </Card>

      <Card aria-labelledby="step-invite">
        <CardHeader titleId="step-invite" title="3. Invitation" description="The link is shown once. Send it to the candidate." actions={<Step done={!!inviteUrl} locked={!eventId} doneLabel="Invited" />} />
        <CardBody>
          <form onSubmit={invite} className="grid gap-4 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
            <Field label="Candidate name">
              <Input name="name" required defaultValue="Ada Lovelace" />
            </Field>
            <Field label="Candidate email">
              <Input name="email" type="email" required defaultValue="ada.lovelace@example.test" />
            </Field>
            <Button type="submit" disabled={!eventId} pending={busy === "invite"}>
              Invite
            </Button>
          </form>
          {inviteUrl ? (
            <a className="mt-4 block rounded-md bg-surface-muted p-3 font-mono text-xs break-all text-accent underline" href={inviteUrl}>
              {inviteUrl}
            </a>
          ) : null}
        </CardBody>
      </Card>

      <Card aria-labelledby="step-report">
        <CardHeader titleId="step-report" title="4. Report" description="Publishing makes the report visible to the candidate." actions={<Step done={!!report} doneLabel="Published" />} />
        <CardBody>
          <div className="flex flex-wrap items-end gap-3">
            <Field label="Attempt id" hint="Shown to the candidate after they submit." className="min-w-48 flex-1">
              <Input value={attemptId} onChange={(event) => setAttemptId(event.target.value.trim())} className="font-mono" />
            </Field>
            <ConfirmDialog
              trigger={<Button disabled={!attemptId}>Publish report</Button>}
              title="Publish this report?"
              description="The candidate will be able to read the score and feedback. A published report cannot be withdrawn here."
              confirmLabel="Publish report"
              onConfirm={publishReport}
            />
          </div>
          <div className="mt-4">
            {report ? (
              <pre className="max-h-96 overflow-auto rounded-md bg-surface-muted p-3 font-mono text-xs">{report}</pre>
            ) : (
              <EmptyState title="No report published yet" description="Enter the attempt id from a submitted exam to publish its report." />
            )}
          </div>
        </CardBody>
      </Card>
    </div>
  );
}

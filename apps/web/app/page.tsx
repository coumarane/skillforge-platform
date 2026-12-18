"use client";

import { FormEvent, useState } from "react";
import { api } from "@/lib/api";

type Me = { userId: string; permissions: string[] };

const STAFF = ["admin@acme.test", "author@acme.test", "recruiter@acme.test", "interviewer@acme.test"];

export default function StaffPage() {
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState("");
  const [versionId, setVersionId] = useState("");
  const [eventId, setEventId] = useState("");
  const [inviteUrl, setInviteUrl] = useState("");
  const [attemptId, setAttemptId] = useState("");
  const [report, setReport] = useState("");

  async function run(action: () => Promise<void>) {
    setError("");
    try {
      await action();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "request failed");
    }
  }

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const email = String(new FormData(event.currentTarget).get("email"));
    await run(async () => {
      await api("/api/v1/auth/dev-login", { method: "POST", body: JSON.stringify({ email }) });
      setMe(await api<Me>("/api/v1/me"));
    });
  }

  async function publishChallenge(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    await run(async () => {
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
    });
  }

  async function schedule(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const start = new Date(Date.now() - 5 * 60 * 1000).toISOString();
    const end = new Date(Date.now() + 2 * 60 * 60 * 1000).toISOString();
    await run(async () => {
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
    });
  }

  async function invite(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    await run(async () => {
      const created = await api<{ token: string }>("/api/v1/invitations", {
        method: "POST",
        body: JSON.stringify({
          eventId,
          email: String(data.get("email")),
          displayName: String(data.get("name")),
        }),
      });
      setInviteUrl(`${window.location.origin}/exam/invite?token=${created.token}`);
    });
  }

  async function publishReport(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    await run(async () => {
      await api(`/api/v1/attempts/${attemptId}/report:publish`, { method: "POST" });
      const published = await api<Record<string, unknown>>(`/api/v1/attempts/${attemptId}/report`);
      setReport(JSON.stringify(published, null, 2));
    });
  }

  return (
    <main className="mx-auto max-w-3xl px-6 py-12">
      <p className="text-xs tracking-[0.2em] uppercase text-stone-500">SkillForge</p>
      <h1 className="mt-2 text-4xl">Staff console</h1>
      <p className="mt-3 max-w-xl text-stone-700">
        Local sign-in for the Acme organization. Create a question, schedule it, and send one invitation.
      </p>
      {error ? <p className="mt-4 rounded border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-900">{error}</p> : null}

      {!me ? (
        <form onSubmit={login} className="mt-8 flex gap-3">
          <select name="email" className="flex-1 rounded border border-stone-300 bg-white px-3 py-2">
            {STAFF.map((email) => (
              <option key={email}>{email}</option>
            ))}
          </select>
          <button className="rounded bg-stone-900 px-4 py-2 text-white" type="submit">
            Sign in
          </button>
        </form>
      ) : (
        <p className="mt-6 text-sm text-stone-600">Signed in. {me.permissions.length} permissions.</p>
      )}

      <section className="mt-10 border-t border-stone-300 pt-6">
        <h2 className="text-2xl">1. Question</h2>
        <form onSubmit={publishChallenge} className="mt-4 grid gap-3">
          <input name="slug" required placeholder="slug" defaultValue={`pk-${Date.now()}`} className="rounded border border-stone-300 bg-white px-3 py-2" />
          <input name="title" required placeholder="title" defaultValue="NULL in a primary key" className="rounded border border-stone-300 bg-white px-3 py-2" />
          <textarea name="instructions" required defaultValue="Choose the correct statement." className="rounded border border-stone-300 bg-white px-3 py-2" />
          <input name="optionA" required defaultValue="A primary key cannot be null." className="rounded border border-stone-300 bg-white px-3 py-2" />
          <input name="optionB" required defaultValue="A primary key may be null." className="rounded border border-stone-300 bg-white px-3 py-2" />
          <select name="correct" className="rounded border border-stone-300 bg-white px-3 py-2">
            <option value="a">Correct answer is A</option>
            <option value="b">Correct answer is B</option>
          </select>
          <button className="w-fit rounded bg-stone-900 px-4 py-2 text-white" type="submit">
            Publish
          </button>
        </form>
        {versionId ? <p className="mt-3 text-sm">Published version {versionId}</p> : null}
      </section>

      <section className="mt-10 border-t border-stone-300 pt-6">
        <h2 className="text-2xl">2. Event</h2>
        <form onSubmit={schedule} className="mt-4 flex gap-3">
          <input name="title" required defaultValue="SQL screen" className="flex-1 rounded border border-stone-300 bg-white px-3 py-2" />
          <button className="rounded bg-stone-900 px-4 py-2 text-white" type="submit" disabled={!versionId}>
            Schedule
          </button>
        </form>
        {eventId ? <p className="mt-3 text-sm">Event {eventId}</p> : null}
      </section>

      <section className="mt-10 border-t border-stone-300 pt-6">
        <h2 className="text-2xl">3. Invitation</h2>
        <form onSubmit={invite} className="mt-4 grid gap-3">
          <input name="name" required defaultValue="Ada Lovelace" className="rounded border border-stone-300 bg-white px-3 py-2" />
          <input name="email" type="email" required defaultValue="ada.lovelace@example.test" className="rounded border border-stone-300 bg-white px-3 py-2" />
          <button className="w-fit rounded bg-stone-900 px-4 py-2 text-white" type="submit" disabled={!eventId}>
            Invite
          </button>
        </form>
        {inviteUrl ? (
          <a className="mt-3 block break-all text-sm underline" href={inviteUrl}>
            {inviteUrl}
          </a>
        ) : null}
      </section>

      <section className="mt-10 border-t border-stone-300 pt-6">
        <h2 className="text-2xl">4. Publish the report</h2>
        <form onSubmit={publishReport} className="mt-4 flex gap-3">
          <input
            required
            value={attemptId}
            onChange={(event) => setAttemptId(event.target.value)}
            placeholder="attempt id from the exam"
            className="flex-1 rounded border border-stone-300 bg-white px-3 py-2"
          />
          <button className="rounded bg-stone-900 px-4 py-2 text-white" type="submit">
            Publish
          </button>
        </form>
        {report ? <pre className="mt-4 overflow-auto rounded bg-white p-3 text-xs">{report}</pre> : null}
      </section>
    </main>
  );
}

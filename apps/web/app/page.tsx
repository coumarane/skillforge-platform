"use client";

import { FormEvent, useEffect, useState } from "react";
import { ApiError, api } from "@/lib/api";
import { SignIn } from "./sign-in";

type Me = { userId: string; email: string | null; displayName: string; permissions: string[] };
type Auth = { state: "loading" } | { state: "signed-out"; error: string | null } | { state: "signed-in"; me: Me };

export default function StaffPage() {
  const [auth, setAuth] = useState<Auth>({ state: "loading" });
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

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const loginError = params.get("login_error");
    if (loginError) window.history.replaceState(null, "", window.location.pathname);
    api<Me>("/api/v1/me")
      .then((me) => setAuth({ state: "signed-in", me }))
      .catch((caught) => {
        if (caught instanceof ApiError && caught.status === 401) setAuth({ state: "signed-out", error: loginError });
        else setAuth({ state: "signed-out", error: "provider_unavailable" });
      });
  }, []);

  async function signOut() {
    await run(async () => {
      const result = await api<{ logoutUrl: string | null }>("/api/v1/auth/logout", { method: "POST" });
      window.location.assign(result.logoutUrl ?? "/");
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

  if (auth.state === "loading") {
    return (
      <main className="flex min-h-screen items-center justify-center" aria-busy="true">
        <p className="text-sm tracking-[0.3em] uppercase text-stone-500">SkillForge</p>
      </main>
    );
  }
  if (auth.state === "signed-out") return <SignIn error={auth.error} />;
  const { me } = auth;

  return (
    <>
    <header className="border-b border-stone-300 bg-white/70">
      <div className="mx-auto flex max-w-3xl items-center justify-between gap-4 px-6 py-3">
        <p className="text-sm tracking-[0.3em] uppercase text-stone-600">SkillForge</p>
        <div className="flex items-center gap-4">
          <div className="text-right leading-tight">
            <p className="text-sm">{me.displayName}</p>
            {me.email ? <p className="text-xs text-stone-500">{me.email}</p> : null}
          </div>
          <button onClick={signOut} className="rounded-md border border-stone-300 px-3 py-1.5 text-sm hover:bg-stone-100" type="button">
            Sign out
          </button>
        </div>
      </div>
    </header>
    <main className="mx-auto max-w-3xl px-6 py-12">
      <h1 className="text-4xl">Staff console</h1>
      <p className="mt-3 max-w-xl text-stone-700">Create a question, schedule it, and send one invitation.</p>
      {error ? (
        <p role="alert" className="mt-4 rounded border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-900">
          {error}
        </p>
      ) : null}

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
    </>
  );
}

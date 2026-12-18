"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";

let redeemStarted = false;

type Item = {
  id: string;
  title: string;
  instructionsMarkdown: string;
  draftVersion: number;
  publicConfig: { options?: { id: string; markdown: string }[] };
};

type Attempt = {
  id: string;
  state: string;
  serverDeadlineAt: string;
  items: Item[];
};

export default function ExamPage() {
  const [attempt, setAttempt] = useState<Attempt | null>(null);
  const [choice, setChoice] = useState("a");
  const [result, setResult] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    const token = new URLSearchParams(window.location.search).get("token");
    const stored = sessionStorage.getItem("sf_attempt_id");
    if (!token && stored) {
      api<Attempt>(`/api/v1/attempts/${stored}`)
        .then(setAttempt)
        .catch((caught: Error) => setError(caught.message));
      return;
    }
    if (!token || redeemStarted) return;
    redeemStarted = true;
    api<{ assignmentId: string }>("/api/v1/invitations:redeem", {
      method: "POST",
      body: JSON.stringify({ token }),
    })
      .then((redeemed) =>
        api<{ id?: string; attemptId?: string }>("/api/v1/attempts", {
          method: "POST",
          body: JSON.stringify({ assignmentId: redeemed.assignmentId }),
        }),
      )
      .then((started) => {
        const id = started.attemptId || started.id || "";
        sessionStorage.setItem("sf_attempt_id", id);
        window.history.replaceState({}, "", "/exam/invite");
        return api<Attempt>(`/api/v1/attempts/${id}`);
      })
      .then(setAttempt)
      .catch((caught: Error) => setError(caught.message));
  }, []);

  async function submit() {
    if (!attempt) return;
    setError("");
    const item = attempt.items[0];
    try {
      await api(`/api/v1/attempts/${attempt.id}/items/${item.id}/draft`, {
        method: "PUT",
        body: JSON.stringify({ draft: { optionId: choice }, draftVersion: item.draftVersion }),
      });
      const submitted = await api<{ state: string; scoreTotal: string }>(`/api/v1/attempts/${attempt.id}:submit`, {
        method: "POST",
      });
      setResult(`${submitted.state} · score ${submitted.scoreTotal} · attempt ${attempt.id}`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "submit failed");
    }
  }

  const item = attempt?.items[0];

  return (
    <main className="mx-auto max-w-2xl px-6 py-12">
      <p className="text-xs tracking-[0.2em] uppercase text-stone-500">SkillForge exam</p>
      <h1 className="mt-2 text-4xl">{item?.title || "Opening your invitation"}</h1>
      {error ? <p className="mt-4 rounded border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-900">{error}</p> : null}
      {item ? (
        <section className="mt-8">
          <p className="text-stone-700">{item.instructionsMarkdown}</p>
          <p className="mt-2 text-sm text-stone-500">Deadline {attempt?.serverDeadlineAt}</p>
          <div className="mt-6 grid gap-3">
            {item.publicConfig.options?.map((option) => (
              <label key={option.id} className="flex gap-3 rounded border border-stone-300 bg-white px-3 py-3">
                <input type="radio" name="choice" value={option.id} checked={choice === option.id} onChange={() => setChoice(option.id)} />
                <span>{option.markdown}</span>
              </label>
            ))}
          </div>
          <button className="mt-6 rounded bg-stone-900 px-4 py-2 text-white" type="button" onClick={submit}>
            Submit
          </button>
          {result ? <p className="mt-4 text-sm">{result}</p> : null}
        </section>
      ) : null}
    </main>
  );
}

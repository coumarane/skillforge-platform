"use client";

import { useEffect, useState } from "react";
import { Wordmark } from "@/components/brand";
import { ThemeToggle } from "@/components/theme-toggle";
import { Button } from "@/components/ui/button";
import { Callout } from "@/components/ui/status";
import { ApiError, api } from "@/lib/api";
import { staffInviteMessages } from "@/lib/messages";

/**
 * Staff invitation landing. The token arrives in the query string, is posted in the
 * body, and is stripped from the address bar so it is not left in history.
 */
export function StaffInvite({ navigate = (url: string) => window.location.assign(url) }: { navigate?: (url: string) => void }) {
  const [token, setToken] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const value = params.get("token");
    if (value) {
      window.history.replaceState(null, "", "/staff/invite");
    }
    setToken(value);
    setReady(true);
  }, []);

  async function accept() {
    if (!token) return;
    setPending(true);
    setError(null);
    try {
      const result = await api<{ authorizationUrl: string }>("/api/v1/auth/login:invitation", {
        method: "POST",
        body: JSON.stringify({ token }),
      });
      navigate(result.authorizationUrl);
    } catch (caught) {
      setError(caught instanceof ApiError ? staffInviteMessages.failed : staffInviteMessages.failed);
      setPending(false);
    }
  }

  return (
    <main className="flex min-h-screen flex-col px-6 py-8">
      <div className="flex items-center justify-between">
        <Wordmark />
        <ThemeToggle />
      </div>
      <div className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center py-12">
        <h1 className="text-2xl font-semibold tracking-tight">{staffInviteMessages.title}</h1>
        <p className="mt-2 text-sm text-muted">{staffInviteMessages.description}</p>
        {!ready ? <p className="mt-8 text-sm text-muted">Loading invitation</p> : null}
        {ready && !token ? (
          <Callout tone="danger" title={staffInviteMessages.missing} className="mt-8" />
        ) : null}
        {error ? (
          <Callout tone="danger" title={error} className="mt-8" />
        ) : null}
        {ready && token ? (
          <Button className="mt-8" size="lg" pending={pending} onClick={() => void accept()}>
            {staffInviteMessages.continue}
          </Button>
        ) : null}
      </div>
    </main>
  );
}

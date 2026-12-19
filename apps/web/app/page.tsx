"use client";

import { useCallback, useEffect, useState } from "react";
import { OrganizationPicker } from "@/components/organization-picker";
import { CandidateNotice, LoadingPage, NoOrganizationPage, UnavailablePage } from "@/components/session-states";
import { ApiError } from "@/lib/api";
import { organizationHref, signInHref } from "@/lib/navigation";
import { type Me, fetchMe } from "@/lib/session";

type Load = { state: "loading" } | { state: "failed"; error: unknown } | { state: "loaded"; me: Me };

/**
 * The entry point after sign-in. It renders no workspace of its own: a staff member with an active
 * organization goes to that organization's overview, and everyone else sees the one screen that applies.
 */
export default function Home() {
  const [load, setLoad] = useState<Load>({ state: "loading" });

  const refresh = useCallback(() => {
    setLoad({ state: "loading" });
    fetchMe()
      .then((me) => {
        if (!me.candidateId && me.activeOrganization) {
          window.location.replace(organizationHref(me.activeOrganization.slug));
          return;
        }
        setLoad({ state: "loaded", me });
      })
      .catch((caught) => {
        if (caught instanceof ApiError && caught.status === 401) {
          // The callback sends sign-in failures to /sign-in; this covers an expired session cookie.
          window.location.replace(signInHref(null, new URLSearchParams(window.location.search).get("login_error")));
          return;
        }
        setLoad({ state: "failed", error: caught });
      });
  }, []);

  useEffect(refresh, [refresh]);

  if (load.state === "loading") return <LoadingPage />;
  if (load.state === "failed") return <UnavailablePage error={load.error} onRetry={refresh} />;
  const { me } = load;
  if (me.candidateId) return <CandidateNotice />;
  if (me.memberships.length === 0) return <NoOrganizationPage />;
  return <OrganizationPicker displayName={me.displayName} memberships={me.memberships} />;
}

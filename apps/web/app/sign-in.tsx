const LOGIN_ERRORS: Record<string, string> = {
  cancelled: "Sign-in was cancelled.",
  expired: "Your sign-in attempt expired. Please try again.",
  no_account: "Your identity is valid, but there is no SkillForge account for it. Ask your organization administrator for access.",
  no_membership: "Your account is not active in any organization. Ask your organization administrator for access.",
  invalid_token: "The identity provider's response could not be verified. Please try again.",
  token_exchange_failed: "The identity provider rejected the sign-in. Please try again.",
  provider_unavailable: "The identity provider is unavailable. Please try again shortly.",
  provider_error: "The identity provider reported an error. Please try again.",
  provider_misconfigured: "Sign-in is misconfigured. Contact your administrator.",
};

export function SignIn({ error, returnTo = "/" }: { error?: string | null; returnTo?: string }) {
  const message = error ? (LOGIN_ERRORS[error] ?? LOGIN_ERRORS.provider_error) : null;
  const href = `/api/v1/auth/login?returnTo=${encodeURIComponent(returnTo)}`;
  return (
    <main className="grid min-h-screen lg:grid-cols-[1.1fr_1fr]">
      <section className="relative hidden overflow-hidden bg-stone-900 p-12 text-stone-100 lg:flex lg:flex-col lg:justify-between">
        <p className="text-sm tracking-[0.3em] uppercase text-stone-400">SkillForge</p>
        <div>
          <h1 className="max-w-md text-5xl leading-tight">Assess engineers on the work they actually do.</h1>
          <p className="mt-6 max-w-md text-lg text-stone-300">
            Author challenges, schedule assessments, and review results with scoring your team can defend.
          </p>
        </div>
        <p className="text-sm text-stone-500">Self-hosted technical assessment platform</p>
        <div aria-hidden className="pointer-events-none absolute -right-24 -bottom-24 h-96 w-96 rounded-full border border-stone-700" />
        <div aria-hidden className="pointer-events-none absolute -right-8 -bottom-8 h-64 w-64 rounded-full border border-stone-700" />
      </section>

      <section className="flex items-center justify-center px-6 py-16">
        <div className="w-full max-w-sm">
          <p className="text-sm tracking-[0.3em] uppercase text-stone-500 lg:hidden">SkillForge</p>
          <h2 className="mt-2 text-3xl">Sign in</h2>
          <p className="mt-3 text-stone-600">Use your organization account to open the staff workspace.</p>

          {message ? (
            <div role="alert" className="mt-6 rounded-md border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-900">
              <span className="font-semibold">Sign-in failed. </span>
              {message}
            </div>
          ) : null}

          <a
            href={href}
            className="mt-8 flex w-full items-center justify-center rounded-md bg-stone-900 px-4 py-3 text-white transition hover:bg-stone-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-stone-900"
          >
            Continue to sign in
          </a>

          <p className="mt-8 border-t border-stone-300 pt-6 text-sm text-stone-500">
            Accounts are managed by your organization administrator. Candidates join through the link in their invitation email and do not
            need an account.
          </p>
        </div>
      </section>
    </main>
  );
}

import { Wordmark } from "@/components/brand";
import { ThemeToggle } from "@/components/theme-toggle";
import { buttonVariants } from "@/components/ui/button";
import { Callout } from "@/components/ui/status";
import { cn } from "@/lib/utils";

const LOGIN_ERRORS: Record<string, string> = {
  cancelled: "Sign-in was cancelled.",
  expired: "Your sign-in attempt expired. Please try again.",
  no_account:
    "Your identity is valid, but there is no SkillForge account for it. Ask your organization administrator for access.",
  no_membership:
    "Your account is not active in any organization. Ask your organization administrator for access.",
  mfa_required:
    "Platform administration needs a second factor. Sign in again with your one-time code.",
  reauthentication_failed:
    "The identity provider did not ask for your credentials again. Sign in again to continue.",
  invalid_token:
    "The identity provider's response could not be verified. Please try again.",
  token_exchange_failed:
    "The identity provider rejected the sign-in. Please try again.",
  provider_unavailable:
    "The identity provider is unavailable. Please try again shortly.",
  provider_error: "The identity provider reported an error. Please try again.",
  provider_misconfigured:
    "Sign-in is misconfigured. Contact your administrator.",
  invitation_invalid:
    "This staff invitation is invalid, expired, used or revoked.",
  invitation_email_mismatch:
    "Sign in with the invited email address. The verified email must match the invitation.",
};

export function SignIn({
  error,
  returnTo = "/",
}: {
  error?: string | null;
  returnTo?: string;
}) {
  const message = error
    ? (LOGIN_ERRORS[error] ?? LOGIN_ERRORS.provider_error)
    : null;
  const href = `/api/v1/auth/login?returnTo=${encodeURIComponent(returnTo)}`;
  return (
    <main className="grid min-h-screen lg:grid-cols-[1.1fr_1fr]">
      <section className="relative hidden overflow-hidden bg-inverse p-12 text-inverse-foreground lg:flex lg:flex-col lg:justify-between">
        <Wordmark />
        <div>
          <h1 className="max-w-md text-4xl leading-tight font-semibold tracking-tight">
            Assess engineers on the work they actually do.
          </h1>
          <p className="mt-6 max-w-md text-lg text-inverse-muted">
            Author challenges, schedule assessments, and review results with
            scoring your team can defend.
          </p>
        </div>
        <p className="text-sm text-inverse-muted">
          Self-hosted technical assessment platform
        </p>
        <div
          aria-hidden
          className="pointer-events-none absolute -right-24 -bottom-24 size-96 rounded-full border border-white/10"
        />
        <div
          aria-hidden
          className="pointer-events-none absolute -right-8 -bottom-8 size-64 rounded-full border border-white/10"
        />
      </section>

      <section className="flex flex-col px-6 py-8">
        <div className="flex justify-end">
          <ThemeToggle />
        </div>
        <div className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center py-12">
          <Wordmark className="lg:hidden" />
          <h2 className="mt-6 text-2xl font-semibold tracking-tight lg:mt-0">
            Sign in
          </h2>
          <p className="mt-2 text-sm text-muted">
            Use your organization account to open the staff workspace.
          </p>

          {message ? (
            <Callout tone="danger" title="Sign-in failed" className="mt-6">
              {message}
            </Callout>
          ) : null}

          <a
            href={href}
            className={cn(buttonVariants({ size: "lg" }), "mt-8 w-full")}
          >
            Continue to sign in
          </a>

          <p className="mt-8 border-t border-border pt-6 text-sm text-muted">
            Accounts are managed by your organization administrator. Candidates
            join through the link in their invitation email and do not need an
            account.
          </p>
        </div>
      </section>
    </main>
  );
}

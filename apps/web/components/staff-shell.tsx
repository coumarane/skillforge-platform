"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { type ReactNode, useCallback, useEffect, useMemo, useState } from "react";
import { Wordmark } from "@/components/brand";
import { OrganizationList } from "@/components/organization-picker";
import { BarePage, CandidateNotice, LoadingPage, NoOrganizationPage, SignOutButton, UnavailablePage } from "@/components/session-states";
import { ThemeToggle } from "@/components/theme-toggle";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogTitle, DialogTrigger } from "@/components/ui/dialog";
import { EmptyState } from "@/components/ui/state";
import { notify } from "@/components/ui/toast";
import { ApiError } from "@/lib/api";
import {
  type NavItem,
  SECTION_LABELS,
  type NavSection,
  allowed,
  itemForPath,
  organizationHref,
  parseOrganizationPath,
  signInHref,
  visibleNavigation,
} from "@/lib/navigation";
import { type Me, type Membership, StaffSessionContext, fetchMe, roleName, shellAccess, switchOrganization } from "@/lib/session";
import { cn } from "@/lib/utils";

type Load = { state: "loading" } | { state: "failed"; error: unknown } | { state: "loaded"; me: Me };

/**
 * Layout for every /orgs/[slug] page. It asks the API who is signed in, then renders exactly one of:
 * sign-in redirect, candidate notice, organization switch prompt, not found, or the staff shell.
 */
export function StaffShell({ slug, children }: { slug: string; children: ReactNode }) {
  const pathname = usePathname();
  const [load, setLoad] = useState<Load>({ state: "loading" });

  const refresh = useCallback(() => {
    setLoad({ state: "loading" });
    fetchMe()
      .then((me) => setLoad({ state: "loaded", me }))
      .catch((caught) => {
        if (caught instanceof ApiError && caught.status === 401) {
          window.location.replace(signInHref(window.location.pathname + window.location.search));
          return;
        }
        setLoad({ state: "failed", error: caught });
      });
  }, []);

  useEffect(refresh, [refresh]);

  if (load.state === "loading") return <LoadingPage />;
  if (load.state === "failed") return <UnavailablePage error={load.error} onRetry={refresh} />;

  const { me } = load;
  const access = shellAccess(me, slug);
  switch (access.kind) {
    case "candidate":
      return <CandidateNotice />;
    case "no-organization":
      return <NoOrganizationPage />;
    case "not-found":
      return (
        <BarePage>
          <NotFound />
        </BarePage>
      );
    case "switch":
      return <SwitchPrompt me={me} target={access.target} destination={pathname} />;
    case "ready":
      return (
        <ReadyShell me={me} organization={access.organization} pathname={pathname}>
          {children}
        </ReadyShell>
      );
  }
}

function ReadyShell({ me, organization, pathname, children }: { me: Me; organization: Membership; pathname: string; children: ReactNode }) {
  const permissions = useMemo(() => new Set(me.permissions), [me.permissions]);
  const session = useMemo(() => ({ me, organization, permissions }), [me, organization, permissions]);
  const rest = parseOrganizationPath(pathname)?.rest ?? "";
  const current = itemForPath(rest);
  const permitted = current !== null && allowed(current, permissions);

  useEffect(() => {
    document.title = `${permitted ? current.label : "Not found"} · ${organization.name} · SkillForge`;
  }, [permitted, current, organization.name]);

  return (
    <StaffSessionContext.Provider value={session}>
      <a
        href="#content"
        className="sr-only z-50 rounded-md bg-surface px-3 py-2 text-sm font-medium focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:shadow-lg"
      >
        Skip to content
      </a>
      <div className="min-h-screen lg:grid lg:grid-cols-[16rem_1fr]">
        <aside className="sticky top-0 hidden h-screen flex-col border-r border-border bg-surface lg:flex">
          <div className="px-4 pt-4">
            <Wordmark className="text-sm" />
          </div>
          <div className="px-3 pt-4">
            <OrganizationSwitcher me={me} organization={organization} />
          </div>
          <Navigation slug={organization.slug} permissions={permissions} currentId={permitted ? current.id : null} className="flex-1 overflow-y-auto px-3 py-4" />
          <UserPanel me={me} className="border-t border-border p-4" />
        </aside>

        <div className="min-w-0">
          <header className="sticky top-0 z-30 flex items-center justify-between gap-3 border-b border-border bg-surface/90 px-4 py-2.5 backdrop-blur lg:hidden">
            <div className="flex min-w-0 items-center gap-2">
              <Wordmark className="text-sm" />
              <span aria-hidden className="text-border-strong">
                /
              </span>
              <span className="truncate text-sm font-medium">{organization.name}</span>
            </div>
            <MobileMenu me={me} organization={organization} permissions={permissions} currentId={permitted ? current.id : null} />
          </header>
          <main id="content" tabIndex={-1} className="mx-auto w-full max-w-5xl px-6 py-10 focus:outline-none">
            {permitted ? children : <NotFound />}
          </main>
        </div>
      </div>
    </StaffSessionContext.Provider>
  );
}

export function Navigation({
  slug,
  permissions,
  currentId,
  className,
  onNavigate,
}: {
  slug: string;
  permissions: ReadonlySet<string>;
  currentId: string | null;
  className?: string;
  onNavigate?: () => void;
}) {
  const items = visibleNavigation(permissions);
  const sections = (Object.keys(SECTION_LABELS) as NavSection[])
    .map((section) => ({ section, items: items.filter((item) => item.section === section) }))
    .filter((group) => group.items.length > 0);
  return (
    <nav aria-label="Main" className={className}>
      {sections.map(({ section, items: sectionItems }) => (
        <div key={section} className="mt-4 first:mt-0">
          <p id={`nav-${section}`} className="px-2 pb-1 text-xs font-medium tracking-wide text-muted uppercase">
            {SECTION_LABELS[section]}
          </p>
          <ul aria-labelledby={`nav-${section}`} className="grid gap-0.5">
            {sectionItems.map((item) => (
              <li key={item.id}>
                <NavLink item={item} slug={slug} current={item.id === currentId} onNavigate={onNavigate} />
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  );
}

function NavLink({ item, slug, current, onNavigate }: { item: NavItem; slug: string; current: boolean; onNavigate?: () => void }) {
  return (
    <Link
      href={organizationHref(slug, item.path)}
      aria-current={current ? "page" : undefined}
      onClick={onNavigate}
      className={cn(
        "flex min-h-8 items-center rounded-md px-2 py-1.5 text-sm text-muted transition-colors hover:bg-surface-muted hover:text-foreground",
        "aria-[current=page]:bg-accent/10 aria-[current=page]:font-medium aria-[current=page]:text-foreground",
      )}
    >
      {item.label}
    </Link>
  );
}

function OrganizationSwitcher({ me, organization }: { me: Me; organization: Membership }) {
  const [open, setOpen] = useState(false);
  const label = (
    <span className="min-w-0 text-left leading-tight">
      <span className="block truncate text-sm font-medium text-foreground">{organization.name}</span>
      <span className="block truncate text-xs text-muted">{organization.roles.map(roleName).join(", ")}</span>
    </span>
  );
  if (me.memberships.length < 2) {
    return <div className="rounded-md border border-border px-3 py-2">{label}</div>;
  }
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger
        aria-label={`${organization.name}. Switch organization`}
        className="flex w-full items-center justify-between gap-2 rounded-md border border-border px-3 py-2 transition-colors hover:border-border-strong hover:bg-surface-muted"
      >
        {label}
        <svg aria-hidden viewBox="0 0 16 16" className="size-4 shrink-0 text-muted">
          <path d="m5 6 3-3 3 3M5 10l3 3 3-3" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </DialogTrigger>
      <DialogContent>
        <DialogTitle>Switch organization</DialogTitle>
        <DialogDescription>What you can see and do depends on your role in the organization you choose.</DialogDescription>
        <OrganizationList memberships={me.memberships} activeId={organization.organizationId} onCurrent={() => setOpen(false)} />
      </DialogContent>
    </Dialog>
  );
}

function UserPanel({ me, className }: { me: Me; className?: string }) {
  return (
    <div className={cn("grid gap-3", className)}>
      <div className="min-w-0 leading-tight">
        <p className="truncate text-sm font-medium">{me.displayName}</p>
        {me.email ? <p className="truncate text-xs text-muted">{me.email}</p> : null}
      </div>
      <ThemeToggle className="w-fit" />
      <div>
        <SignOutButton />
      </div>
    </div>
  );
}

function MobileMenu({
  me,
  organization,
  permissions,
  currentId,
}: {
  me: Me;
  organization: Membership;
  permissions: ReadonlySet<string>;
  currentId: string | null;
}) {
  const [open, setOpen] = useState(false);
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="secondary" size="sm">
          Menu
        </Button>
      </DialogTrigger>
      <DialogContent className="top-0 left-0 h-full max-h-none w-72 max-w-[85vw] translate-x-0 translate-y-0 content-start overflow-y-auto rounded-none rounded-r-lg p-4">
        <DialogTitle className="sr-only">Menu</DialogTitle>
        <DialogDescription className="sr-only">Navigation for {organization.name}</DialogDescription>
        <OrganizationSwitcher me={me} organization={organization} />
        <Navigation slug={organization.slug} permissions={permissions} currentId={currentId} onNavigate={() => setOpen(false)} />
        <UserPanel me={me} className="border-t border-border pt-4" />
      </DialogContent>
    </Dialog>
  );
}

/** A deep link into an organization the user belongs to but has not made active. */
function SwitchPrompt({ me, target, destination }: { me: Me; target: Membership; destination: string }) {
  const [pending, setPending] = useState(false);
  return (
    <BarePage>
      <h1 className="text-2xl font-semibold tracking-tight">Open {target.name}?</h1>
      <p className="mt-2 text-sm text-muted">
        {me.activeOrganization
          ? `This page belongs to ${target.name}, and you are working in ${me.activeOrganization.name}. Switching changes what you can see and do.`
          : `You will work in ${target.name} as ${target.roles.map(roleName).join(", ")}.`}
      </p>
      <div className="mt-8 flex flex-wrap gap-3">
        <Button
          pending={pending}
          onClick={() => {
            setPending(true);
            switchOrganization(target, destination).catch((caught) => {
              notify.error(caught);
              setPending(false);
            });
          }}
        >
          Switch to {target.name}
        </Button>
        {me.activeOrganization ? (
          <Link href={organizationHref(me.activeOrganization.slug)} className="inline-flex items-center px-2 text-sm text-accent underline">
            Stay in {me.activeOrganization.name}
          </Link>
        ) : (
          <Link href="/" className="inline-flex items-center px-2 text-sm text-accent underline">
            Choose another organization
          </Link>
        )}
      </div>
    </BarePage>
  );
}

/** Same answer for a page that does not exist and one the role cannot open, as the API does. */
export function NotFound() {
  return (
    <div className="grid gap-4">
      <h1 className="text-2xl font-semibold tracking-tight">Page not found</h1>
      <EmptyState title="There is nothing here" description="The page does not exist, or your role in this organization cannot open it." action={<Link href="/" className="text-sm text-accent underline">Go to your workspace</Link>} />
    </div>
  );
}

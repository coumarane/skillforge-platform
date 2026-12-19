"use client";

import Link from "next/link";
import { PageHeader } from "@/components/page-header";
import { QUICK_ASSESSMENT_PERMISSIONS, QuickAssessment } from "@/components/quick-assessment";
import { organizationHref, visibleNavigation } from "@/lib/navigation";
import { roleName, useStaffSession } from "@/lib/session";

export default function OverviewPage() {
  const { me, organization, permissions } = useStaffSession();
  const destinations = visibleNavigation(permissions).filter((item) => item.id !== "overview");
  const quickAssessment = QUICK_ASSESSMENT_PERMISSIONS.every((permission) => permissions.has(permission));
  const firstName = me.displayName.split(" ")[0] || me.displayName;

  return (
    <div className="grid gap-10">
      <PageHeader
        title={`Welcome, ${firstName}`}
        description={`You are working in ${organization.name} as ${organization.roles.map(roleName).join(", ")}.`}
      />

      <section aria-labelledby="destinations">
        <h2 id="destinations" className="text-sm font-medium text-muted">
          Your areas
        </h2>
        <ul className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {destinations.map((item) => (
            <li key={item.id}>
              <Link
                href={organizationHref(organization.slug, item.path)}
                className="block h-full rounded-lg border border-border bg-surface p-4 transition-colors hover:border-border-strong hover:bg-surface-muted"
              >
                <span className="block font-medium">{item.label}</span>
                <span className="mt-1 block text-sm text-muted">{item.description}</span>
              </Link>
            </li>
          ))}
        </ul>
      </section>

      {quickAssessment ? (
        <section aria-labelledby="quick-assessment" className="grid gap-4">
          <div>
            <h2 id="quick-assessment" className="text-lg font-semibold">
              Quick assessment
            </h2>
            <p className="mt-1 text-sm text-muted">Create a question, schedule it, send one invitation, and publish the report.</p>
          </div>
          <QuickAssessment />
        </section>
      ) : null}
    </div>
  );
}

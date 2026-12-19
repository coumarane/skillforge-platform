"use client";

import { PageHeader } from "@/components/page-header";
import { EmptyState } from "@/components/ui/state";
import { NAVIGATION } from "@/lib/navigation";

/**
 * A navigation destination whose screens are not built yet. The shell has already checked that the
 * role may open it; the API will check again when the screen starts calling it.
 */
export function PlannedScreen({ id, detail }: { id: string; detail: string }) {
  const item = NAVIGATION.find((candidate) => candidate.id === id);
  if (!item) throw new Error(`unknown navigation item ${id}`);
  return (
    <div className="grid gap-8">
      <PageHeader title={item.label} description={item.description} />
      <EmptyState title="This screen is not built yet" description={detail} />
    </div>
  );
}

import Link from "next/link";
import { BarePage } from "@/components/session-states";
import { EmptyState } from "@/components/ui/state";

export default function NotFoundPage() {
  return (
    <BarePage>
      <h1 className="text-2xl font-semibold tracking-tight">Page not found</h1>
      <div className="mt-6">
        <EmptyState
          title="There is nothing here"
          description="Check the address, or go back to your workspace."
          action={
            <Link href="/" className="text-sm text-accent underline">
              Go to your workspace
            </Link>
          }
        />
      </div>
    </BarePage>
  );
}

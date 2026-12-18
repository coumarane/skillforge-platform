import type { ReactNode } from "react";
import { cn } from "@/lib/utils";
import { Button } from "./button";
import { ToneIcon } from "./status";

/** Placeholder for a data region that is loading. Mark the region aria-busy. */
export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden className={cn("animate-pulse rounded-md bg-surface-muted", className)} />;
}

export function EmptyState({ title, description, action }: { title: ReactNode; description?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed border-border-strong px-6 py-10 text-center">
      <ToneIcon tone="neutral" className="size-5 text-muted" />
      <p className="font-medium text-foreground">{title}</p>
      {description ? <p className="max-w-sm text-sm text-muted">{description}</p> : null}
      {action ? <div className="mt-2">{action}</div> : null}
    </div>
  );
}

export function ErrorState({
  title = "Something went wrong",
  message,
  correlationId,
  onRetry,
  className,
}: {
  title?: ReactNode;
  message?: ReactNode;
  correlationId?: string | null;
  onRetry?: () => void;
  className?: string;
}) {
  return (
    <div role="alert" className={cn("flex flex-col items-center gap-2 rounded-lg border border-border bg-surface px-6 py-10 text-center", className)}>
      <ToneIcon tone="danger" className="size-5 text-danger" />
      <p className="font-semibold text-foreground">{title}</p>
      {message ? <p className="max-w-sm text-sm text-muted">{message}</p> : null}
      {correlationId ? <p className="font-mono text-xs text-muted">Correlation id {correlationId}</p> : null}
      {onRetry ? (
        <Button variant="secondary" size="sm" className="mt-2" onClick={onRetry}>
          Try again
        </Button>
      ) : null}
    </div>
  );
}

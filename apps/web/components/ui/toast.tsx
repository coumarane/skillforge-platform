"use client";

import { useSyncExternalStore } from "react";
import { Toaster as Sonner, toast as sonner } from "sonner";
import { ApiError } from "@/lib/api";
import { currentTheme, subscribe } from "@/lib/theme";
import { ToneIcon } from "./status";

export function Toaster() {
  const theme = useSyncExternalStore(subscribe, currentTheme, () => "light" as const);
  return (
    <Sonner
      theme={theme}
      position="bottom-right"
      closeButton
      expand
      icons={{
        success: <ToneIcon tone="success" className="size-4 text-success" />,
        error: <ToneIcon tone="danger" className="size-4 text-danger" />,
        warning: <ToneIcon tone="warning" className="size-4 text-warning" />,
        info: <ToneIcon tone="info" className="size-4 text-info" />,
      }}
      toastOptions={{
        classNames: {
          toast: "!rounded-lg !border !border-border !bg-surface !text-foreground !shadow-lg",
          title: "!font-semibold",
          description: "!text-muted !font-mono !text-xs",
          closeButton: "!size-7 !border-border !bg-surface !text-foreground",
        },
      }}
    />
  );
}

/** Toasts. Errors carry the correlation id so a support request can quote it. */
export const notify = {
  success(message: string, description?: string) {
    sonner.success(message, { description });
  },
  error(error: unknown, fallback = "Something went wrong") {
    const message = error instanceof Error && error.message ? error.message : fallback;
    const correlationId = error instanceof ApiError ? error.correlationId : null;
    sonner.error(message, {
      description: correlationId ? `Correlation id ${correlationId}` : undefined,
      duration: 10_000,
    });
  },
};

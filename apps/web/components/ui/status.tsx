import type { ReactNode } from "react";
import { cn } from "@/lib/utils";

export type Tone = "neutral" | "info" | "success" | "warning" | "danger";

const toneClass: Record<Tone, string> = {
  neutral: "bg-surface-muted text-muted border-border",
  info: "bg-info-subtle text-info border-transparent",
  success: "bg-success-subtle text-success border-transparent",
  warning: "bg-warning-subtle text-warning border-transparent",
  danger: "bg-danger-subtle text-danger border-transparent",
};

/** Each tone has its own shape, so status never depends on color alone. The label is always text. */
export function ToneIcon({ tone, className }: { tone: Tone; className?: string }) {
  const common = { "aria-hidden": true, viewBox: "0 0 16 16", className: cn("size-3.5 shrink-0", className) } as const;
  switch (tone) {
    case "success":
      return (
        <svg {...common}>
          <circle cx="8" cy="8" r="7" fill="currentColor" />
          <path d="m4.8 8.2 2.1 2.1 4.3-4.6" fill="none" stroke="var(--surface)" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      );
    case "warning":
      return (
        <svg {...common}>
          <path d="M8 1.5 15 14H1z" fill="currentColor" />
          <path d="M8 6v3.5M8 11.6v.1" stroke="var(--surface)" strokeWidth="1.8" strokeLinecap="round" />
        </svg>
      );
    case "danger":
      return (
        <svg {...common}>
          <path d="M5.1 1h5.8L15 5.1v5.8L10.9 15H5.1L1 10.9V5.1z" fill="currentColor" />
          <path d="m5.6 5.6 4.8 4.8m0-4.8-4.8 4.8" stroke="var(--surface)" strokeWidth="1.8" strokeLinecap="round" />
        </svg>
      );
    case "info":
      return (
        <svg {...common}>
          <circle cx="8" cy="8" r="7" fill="currentColor" />
          <path d="M8 7.2v4M8 4.6v.1" stroke="var(--surface)" strokeWidth="1.8" strokeLinecap="round" />
        </svg>
      );
    default:
      return (
        <svg {...common}>
          <circle cx="8" cy="8" r="5.5" fill="none" stroke="currentColor" strokeWidth="1.8" />
        </svg>
      );
  }
}

export function StatusBadge({ tone = "neutral", children, className }: { tone?: Tone; children: ReactNode; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-xs font-medium", toneClass[tone], className)}>
      <ToneIcon tone={tone} />
      {children}
    </span>
  );
}

/** An inline message. role="alert" for danger so it is announced; status otherwise. */
export function Callout({
  tone = "info",
  title,
  children,
  className,
}: {
  tone?: Exclude<Tone, "neutral">;
  title: ReactNode;
  children?: ReactNode;
  className?: string;
}) {
  return (
    <div
      role={tone === "danger" ? "alert" : "status"}
      className={cn("flex gap-3 rounded-md px-4 py-3 text-sm", toneClass[tone].replace(/text-\S+/, "text-foreground"), className)}
    >
      <ToneIcon tone={tone} className={cn("mt-0.5 size-4", { info: "text-info", success: "text-success", warning: "text-warning", danger: "text-danger" }[tone])} />
      <div className="min-w-0">
        <p className="font-semibold">{title}</p>
        {children ? <div className="mt-1 break-words">{children}</div> : null}
      </div>
    </div>
  );
}

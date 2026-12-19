"use client";

import { useId, useSyncExternalStore } from "react";
import { readPreference, setPreference, subscribe, type ThemePreference } from "@/lib/theme";
import { cn } from "@/lib/utils";

const OPTIONS: { value: ThemePreference; label: string }[] = [
  { value: "system", label: "System" },
  { value: "light", label: "Light" },
  { value: "dark", label: "Dark" },
];

/** Native radio group: arrow keys move between options, and the choice is announced. */
export function ThemeToggle({ className }: { className?: string }) {
  const preference = useSyncExternalStore(subscribe, readPreference, () => "system" as const);
  // A unique group name, so two toggles on one page (sidebar and menu) do not share radio state.
  const name = useId();
  return (
    <fieldset className={cn("inline-flex rounded-md border border-border bg-surface-muted p-0.5", className)}>
      <legend className="sr-only">Theme</legend>
      {OPTIONS.map((option) => (
        <label
          key={option.value}
          className="relative cursor-pointer rounded px-2.5 py-1 text-xs font-medium text-muted has-checked:bg-surface has-checked:text-foreground has-checked:shadow-sm has-focus-visible:outline-2 has-focus-visible:outline-ring"
        >
          <input
            type="radio"
            name={name}
            value={option.value}
            checked={preference === option.value}
            onChange={() => setPreference(option.value)}
            className="sr-only"
          />
          {option.label}
        </label>
      ))}
    </fieldset>
  );
}

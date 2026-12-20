export const DIFFICULTIES = ["beginner", "intermediate", "advanced", "expert"] as const;

export type Difficulty = (typeof DIFFICULTIES)[number];

export function splitList(value: string): string[] {
  return value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

export function joinList(values: string[] | undefined): string {
  return (values ?? []).join(", ");
}

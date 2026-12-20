export type RubricCriterionDraft = {
  key: string;
  name: string;
  weight: string;
  maxScore: string;
  notes: string;
};

export type StoredCriterion = {
  key: string;
  name: string;
  weight: number;
  maxScore: number;
  notes?: string;
};

export const DEFAULT_RUBRIC: RubricCriterionDraft[] = [
  { key: "correctness", name: "Correctness", weight: "1", maxScore: "1", notes: "" },
];

export function isRubricType(type: string) {
  return type === "free_text" || type === "scenario";
}

export function rubricPayload(rows: RubricCriterionDraft[]) {
  return rows.map((row) => ({
    key: row.key.trim(),
    name: row.name.trim(),
    weight: Number(row.weight),
    maxScore: Number(row.maxScore),
    notes: row.notes.trim(),
  }));
}

export function rubricFromStored(rows: StoredCriterion[] | undefined): RubricCriterionDraft[] {
  if (!rows?.length) return DEFAULT_RUBRIC.map((row) => ({ ...row }));
  return rows.map((row) => ({
    key: row.key,
    name: row.name,
    weight: String(row.weight),
    maxScore: String(row.maxScore),
    notes: row.notes ?? "",
  }));
}

export function rubricRowsValid(rows: RubricCriterionDraft[]) {
  if (rows.length === 0) return false;
  const keys = rows.map((row) => row.key.trim());
  if (keys.some((key) => !key) || new Set(keys).size !== keys.length) return false;
  return rows.every((row) => row.name.trim() && Number(row.weight) > 0 && Number(row.maxScore) > 0);
}

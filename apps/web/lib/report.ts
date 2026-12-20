export type SkillListing = { skillKey: string; skillName: string; score: number; maxScore: number };

export type PublishedComment = { reviewId: string; itemId: string; criterionKey: string; comments: string };

export type ReportSnapshot = {
  scoreTotal: number;
  scoreMax: number;
  statement: string;
  items: { itemId: string; score: number | null; criteria: { criterionKey: string; score: number | null; maxScore: number; skills: string[] }[] }[];
  skillGroups: { skillKey: string; skillName: string; score: number; maxScore: number }[];
  strengths?: SkillListing[];
  weaknesses?: SkillListing[];
  skillListing?: string;
  comments?: PublishedComment[];
};

export type ReportView = { attemptId: string; state: string; snapshot: ReportSnapshot };

export type Criterion = {
  id: string;
  key: string;
  name: string;
  maxScore: number;
  strategyKey: string;
  required: boolean;
};

export type ManualReview = {
  id: string;
  criterionId: string;
  score: number;
  comments: string;
  official: boolean;
};

export type EvaluationRow = {
  id: string;
  criterionId: string;
  criterionKey: string;
  score: number | null;
  maxScore: number | null;
  strategyKey: string;
  strategyVersion: string;
  state: string;
  official: boolean;
  advisory: boolean;
  attemptNumber: number;
  evidence: Record<string, unknown>;
};

export type ItemEvaluations = {
  attemptId: string;
  itemId: string;
  criteria: Criterion[];
  evaluations: EvaluationRow[];
  manualReviews: ManualReview[];
};

export function automatedEvaluations(item: ItemEvaluations): EvaluationRow[] {
  return (item.evaluations ?? []).filter((row) => row.strategyKey !== "manual_rubric" && !row.advisory);
}

export function evidenceText(evidence: Record<string, unknown>): string {
  return Object.entries(evidence)
    .map(([key, value]) => `${key}: ${typeof value === "string" || typeof value === "number" || typeof value === "boolean" ? String(value) : JSON.stringify(value)}`)
    .join(" · ");
}

export function officialReview(evaluations: ItemEvaluations, criterionId: string): ManualReview | undefined {
  return evaluations.manualReviews.find((row) => row.criterionId === criterionId && row.official);
}

export function officialComments(items: ItemEvaluations[]): { reviewId: string; criterionName: string; comments: string }[] {
  const rows: { reviewId: string; criterionName: string; comments: string }[] = [];
  for (const item of items) {
    for (const criterion of item.criteria) {
      const official = officialReview(item, criterion.id);
      if (official?.comments.trim()) {
        rows.push({ reviewId: official.id, criterionName: criterion.name, comments: official.comments });
      }
    }
  }
  return rows;
}

export function rubricComplete(items: ItemEvaluations[]): boolean {
  for (const item of items) {
    for (const criterion of item.criteria) {
      if (criterion.strategyKey === "manual_rubric" && criterion.required && !officialReview(item, criterion.id)) {
        return false;
      }
    }
  }
  return items.length > 0;
}

export function answerText(draft: { text?: string; optionId?: string; optionIds?: string[] } | null | undefined): string {
  if (!draft) return "";
  if (draft.text?.trim()) return draft.text;
  if (draft.optionId) return draft.optionId;
  if (draft.optionIds?.length) return draft.optionIds.join(", ");
  return "";
}

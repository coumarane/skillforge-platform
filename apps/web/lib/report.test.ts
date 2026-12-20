import { describe, expect, it } from "vitest";
import { answerText, automatedEvaluations, evidenceText, officialComments, rubricComplete, type ItemEvaluations } from "./report";

const incomplete: ItemEvaluations = {
  attemptId: "att-1",
  itemId: "item-1",
  criteria: [{ id: "c-1", key: "clarity", name: "Clarity", maxScore: 5, strategyKey: "manual_rubric", required: true }],
  evaluations: [],
  manualReviews: [],
};

describe("report helpers", () => {
  it("keeps publish blocked until every required rubric row has an official score", () => {
    expect(rubricComplete([incomplete])).toBe(false);
    expect(
      rubricComplete([
        {
          ...incomplete,
          manualReviews: [{ id: "r-1", criterionId: "c-1", score: 4, comments: "Clear.", official: true }],
        },
      ]),
    ).toBe(true);
  });

  it("reads free-text answers from the draft", () => {
    expect(answerText({ text: "The deploy rolled out a bad config." })).toBe("The deploy rolled out a bad config.");
    expect(answerText(null)).toBe("");
  });

  it("keeps automated rows and formats evidence without an answer key", () => {
    const rows = automatedEvaluations({
      ...incomplete,
      evaluations: [
        {
          id: "e-1",
          criterionId: "c-2",
          criterionKey: "correctness",
          score: 0,
          maxScore: 1,
          strategyKey: "exact_match",
          strategyVersion: "1",
          state: "succeeded",
          official: true,
          advisory: false,
          attemptNumber: 1,
          evidence: { matched: false },
        },
      ],
    });
    expect(rows).toHaveLength(1);
    expect(evidenceText(rows[0].evidence)).toBe("matched: false");
  });

  it("lists official comments that a publisher can include", () => {
    expect(
      officialComments([
        {
          ...incomplete,
          manualReviews: [
            { id: "r-1", criterionId: "c-1", score: 4, comments: "Clear.", official: true },
            { id: "r-0", criterionId: "c-1", score: 3, comments: "Earlier.", official: false },
          ],
        },
      ]),
    ).toEqual([{ reviewId: "r-1", criterionName: "Clarity", comments: "Clear." }]);
  });
});

import { describe, expect, it } from "vitest";
import { answerText, rubricComplete, type ItemEvaluations } from "./report";

const incomplete: ItemEvaluations = {
  attemptId: "att-1",
  itemId: "item-1",
  criteria: [{ id: "c-1", key: "clarity", name: "Clarity", maxScore: 5, strategyKey: "manual_rubric", required: true }],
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
});

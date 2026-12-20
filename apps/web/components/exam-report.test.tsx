import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { QueryProvider } from "@/components/query-provider";

const { ExamReport } = await import("./exam-report");

afterEach(cleanup);

function json(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } });
}

describe("ExamReport", () => {
  it("hides an unpublished report", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(json({ detail: "not found" }, 404));
    render(
      <QueryProvider>
        <ExamReport attemptId="att-1" />
      </QueryProvider>,
    );
    expect(await screen.findByText("Your report is not published yet.")).toBeTruthy();
  });

  it("shows the published snapshot", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      json({
        attemptId: "att-1",
        state: "published",
        snapshot: {
          scoreTotal: 4,
          scoreMax: 5,
          statement: "A person decides employment outcomes.",
          items: [{ itemId: "item-1", score: 4, criteria: [{ criterionKey: "clarity", score: 4, maxScore: 5, skills: [] }] }],
          skillGroups: [{ skillKey: "sql", skillName: "SQL", score: 4, maxScore: 5 }],
          strengths: [{ skillKey: "sql", skillName: "SQL", score: 4, maxScore: 5 }],
          weaknesses: [],
          skillListing: "Strengths and weaknesses list higher- and lower-scoring skills from the published scores. They are descriptive and are not a hiring rank.",
          comments: [{ reviewId: "r-1", itemId: "item-1", criterionKey: "clarity", comments: "Clear write-up." }],
        },
      }),
    );
    render(
      <QueryProvider>
        <ExamReport attemptId="att-1" />
      </QueryProvider>,
    );
    expect(await screen.findByText("Score: 4 / 5")).toBeTruthy();
    expect(screen.getByText("A person decides employment outcomes.")).toBeTruthy();
    expect(screen.getAllByText("SQL: 4 / 5").length).toBeGreaterThan(0);
    expect(screen.getByText(/not a hiring rank/)).toBeTruthy();
    expect(screen.getByText("clarity: Clear write-up.")).toBeTruthy();
  });
});

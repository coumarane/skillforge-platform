import { describe, expect, it } from "vitest";
import { formatRemaining, remainingSeconds, serverWins } from "./deadline";

describe("remainingSeconds", () => {
  it("interpolates from the server timestamps and never goes negative", () => {
    const receivedAt = Date.parse("2026-12-19T12:00:00Z");
    expect(remainingSeconds("2026-12-19T12:00:00Z", "2026-12-19T12:10:00Z", receivedAt, receivedAt)).toBe(600);
    expect(remainingSeconds("2026-12-19T12:00:00Z", "2026-12-19T12:10:00Z", receivedAt, receivedAt + 90_000)).toBe(510);
    expect(remainingSeconds("2026-12-19T12:00:00Z", "2026-12-19T12:10:00Z", receivedAt, receivedAt + 700_000)).toBe(0);
  });

  it("lets the server win when interpolation drifts by more than two seconds", () => {
    expect(serverWins(100, 100)).toBe(false);
    expect(serverWins(100, 98)).toBe(false);
    expect(serverWins(100, 97)).toBe(true);
  });

  it("formats a clock the countdown can announce", () => {
    expect(formatRemaining(3661)).toBe("1:01:01");
  });
});

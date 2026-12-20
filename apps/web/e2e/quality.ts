import AxeBuilder from "@axe-core/playwright";
import { expect, type Page } from "@playwright/test";
import { appendFileSync, mkdirSync } from "node:fs";
import { join } from "node:path";

export const VIEWPORTS = [
  { name: "mobile", width: 375, height: 812 },
  { name: "tablet", width: 768, height: 1024 },
  { name: "desktop", width: 1440, height: 900 },
] as const;

const BLOCKING = new Set(["serious", "critical"]);
const RESULTS = join(__dirname, "..", "test-results", "quality.jsonl");

function record(entry: Record<string, unknown>): void {
  mkdirSync(join(__dirname, "..", "test-results"), { recursive: true });
  appendFileSync(RESULTS, `${JSON.stringify(entry)}\n`);
}

/**
 * WCAG 2.1 A/AA scan with axe-core, then a horizontal-overflow check at mobile, tablet and desktop widths.
 * Serious and critical violations fail the test; moderate and minor ones are recorded for the report.
 */
export async function checkPage(page: Page, name: string): Promise<void> {
  const original = page.viewportSize();
  await page.waitForLoadState("networkidle").catch(() => undefined);
  const scan = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]).analyze();
  const blocking = scan.violations.filter((violation) => BLOCKING.has(violation.impact ?? ""));
  record({
    page: name,
    kind: "axe",
    violations: scan.violations.map((violation) => ({ id: violation.id, impact: violation.impact, nodes: violation.nodes.length })),
  });
  expect(
    blocking.map((violation) => `${violation.id} (${violation.impact}): ${violation.nodes.map((node) => node.target.join(" ")).join(", ")}`),
    `${name}: serious or critical accessibility violations`,
  ).toEqual([]);
  for (const viewport of VIEWPORTS) {
    await page.setViewportSize({ width: viewport.width, height: viewport.height });
    await page.waitForTimeout(150);
    const { overflow, offenders } = await page.evaluate(() => {
      const width = document.documentElement.clientWidth;
      const offenders = Array.from(document.body.querySelectorAll<HTMLElement>("*"))
        .filter((element) => element.getBoundingClientRect().right > width + 1)
        .filter((element) => !element.parentElement || element.parentElement.getBoundingClientRect().right <= width + 1)
        .slice(0, 5)
        .map((element) => `${element.tagName.toLowerCase()}.${element.className.toString().split(" ").slice(0, 4).join(".")}`);
      return { overflow: document.documentElement.scrollWidth - width, offenders };
    });
    record({ page: name, kind: "layout", viewport: viewport.name, overflowPx: overflow });
    expect(overflow, `${name}: horizontal overflow at ${viewport.name} ${viewport.width}px from ${offenders.join(", ")}`).toBeLessThanOrEqual(1);
  }
  if (original) await page.setViewportSize(original);
}

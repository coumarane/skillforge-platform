import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const css = readFileSync(join(__dirname, "../app/globals.css"), "utf8");

function block(selector: string): Record<string, string> {
  const start = css.indexOf(`${selector} {`);
  if (start < 0) throw new Error(`missing ${selector}`);
  const body = css.slice(css.indexOf("{", start) + 1, css.indexOf("}", start));
  return Object.fromEntries([...body.matchAll(/--([a-z-]+):\s*(#[0-9a-f]{6});/g)].map((m) => [m[1], m[2]]));
}

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

export function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

// [foreground, background, minimum ratio]. 4.5 for text, 3 for focus rings and control borders (WCAG 1.4.11).
const PAIRS: [string, string, number][] = [
  ...["background", "surface", "surface-muted"].flatMap((bg): [string, string, number][] => [
    ["foreground", bg, 4.5],
    ["muted", bg, 4.5],
    ["accent", bg, 4.5],
    ["danger", bg, 4.5],
    ["warning", bg, 4.5],
    ["success", bg, 4.5],
    ["ring", bg, 3],
    ["border-strong", bg, 3],
  ]),
  ["accent-foreground", "accent", 4.5],
  ["accent-foreground", "accent-hover", 4.5],
  ["danger-foreground", "danger", 4.5],
  ["danger-foreground", "danger-hover", 4.5],
  ["danger", "danger-subtle", 4.5],
  ["warning", "warning-subtle", 4.5],
  ["success", "success-subtle", 4.5],
  ["info", "info-subtle", 4.5],
  ["foreground", "danger-subtle", 4.5],
  ["foreground", "warning-subtle", 4.5],
  ["foreground", "success-subtle", 4.5],
  ["foreground", "info-subtle", 4.5],
  ["inverse-foreground", "inverse", 4.5],
  ["inverse-muted", "inverse", 4.5],
];

describe.each([
  ["light", block('[data-theme="light"]')],
  ["dark", block('[data-theme="dark"]')],
])("%s theme", (_name, tokens) => {
  it("defines the same token names as the other theme", () => {
    expect(Object.keys(tokens).sort()).toEqual(Object.keys(block('[data-theme="dark"]')).sort());
  });

  it.each(PAIRS)("%s on %s meets %d:1", (fg, bg, min) => {
    expect(tokens[fg], fg).toBeDefined();
    expect(tokens[bg], bg).toBeDefined();
    expect(contrast(tokens[fg], tokens[bg])).toBeGreaterThanOrEqual(min);
  });
});

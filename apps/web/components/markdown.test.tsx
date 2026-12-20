import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { Markdown } from "@/components/markdown";
import { safeMarkdownUrl } from "@/lib/markdown";

afterEach(() => cleanup());

describe("Markdown", () => {
  it("renders headings and lists as sanitized HTML", () => {
    render(<Markdown source={"## Task\n\n- Read the table\n- Choose one"} />);
    expect(screen.getByRole("heading", { level: 2, name: "Task" })).toBeTruthy();
    expect(screen.getByRole("list")).toBeTruthy();
    expect(screen.getByText("Read the table")).toBeTruthy();
  });

  it("does not insert raw HTML or executable URLs", () => {
    const { container } = render(
      <Markdown source={'Choose one.\n\n<script>alert(1)</script>\n\n[run](javascript:alert(1))\n\n<img src=x onerror=alert(1)>'} />,
    );
    expect(container.querySelector("script")).toBeNull();
    expect(container.querySelector("img")).toBeNull();
    expect(container.innerHTML).not.toContain("javascript:");
    expect(container.textContent).toContain("Choose one.");
    expect(container.querySelector("a")?.getAttribute("href") ?? "").not.toContain("javascript:");
  });

  it("keeps option Markdown inline so it can sit inside a label", () => {
    const { container } = render(<Markdown inline source="A **primary** key." />);
    expect(container.querySelector("p")).toBeNull();
    expect(screen.getByText("primary")).toBeTruthy();
  });
});

describe("safeMarkdownUrl", () => {
  it("allows http, https, mailto and relative paths, and drops other protocols", () => {
    expect(safeMarkdownUrl("https://docs.example.test/sql")).toBe("https://docs.example.test/sql");
    expect(safeMarkdownUrl("mailto:author@acme.test")).toBe("mailto:author@acme.test");
    expect(safeMarkdownUrl("/exam/attempt")).toBe("/exam/attempt");
    expect(safeMarkdownUrl("javascript:alert(1)")).toBe("");
    expect(safeMarkdownUrl("data:text/html,hi")).toBe("");
  });
});

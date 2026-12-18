import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { Field } from "./field";
import { Input } from "./input";
import { StatusBadge } from "./status";

afterEach(cleanup);

describe("Field", () => {
  it("names the control and links hint and error", () => {
    render(
      <Field label="Slug" hint="Lowercase letters and dashes" error="Already taken">
        <Input name="slug" />
      </Field>,
    );
    const input = screen.getByRole("textbox", { name: "Slug" });
    expect(input.getAttribute("aria-invalid")).toBe("true");
    const described = (input.getAttribute("aria-describedby") ?? "").split(" ").map((id) => document.getElementById(id)?.textContent);
    expect(described).toEqual(["Lowercase letters and dashes", "Error: Already taken"]);
  });
});

describe("StatusBadge", () => {
  it("always carries a text label", () => {
    render(<StatusBadge tone="danger">Expired</StatusBadge>);
    expect(screen.getByText("Expired")).toBeTruthy();
  });
});

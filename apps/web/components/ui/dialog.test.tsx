import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { Button } from "./button";
import { ConfirmDialog } from "./dialog";

afterEach(cleanup);

function setup(onConfirm: () => Promise<unknown> | unknown = () => undefined) {
  const user = userEvent.setup();
  render(
    <>
      <button type="button">Before</button>
      <ConfirmDialog
        trigger={<Button>Publish report</Button>}
        title="Publish this report?"
        description="The candidate will be able to read it."
        confirmLabel="Publish"
        onConfirm={onConfirm}
      />
      <button type="button">After</button>
    </>,
  );
  return { user, trigger: screen.getByRole("button", { name: "Publish report" }) };
}

describe("ConfirmDialog", () => {
  it("moves focus into the dialog and keeps Tab inside it", async () => {
    const { user, trigger } = setup();
    await user.click(trigger);
    const dialog = screen.getByRole("dialog", { name: "Publish this report?" });
    expect(dialog.contains(document.activeElement)).toBe(true);

    for (let i = 0; i < 5; i += 1) {
      await user.tab();
      expect(dialog.contains(document.activeElement), `after Tab ${i + 1}`).toBe(true);
    }
    for (let i = 0; i < 5; i += 1) {
      await user.tab({ shift: true });
      expect(dialog.contains(document.activeElement), `after Shift+Tab ${i + 1}`).toBe(true);
    }
  });

  it("closes on Escape and returns focus to the trigger", async () => {
    const { user, trigger } = setup();
    await user.click(trigger);
    await user.keyboard("{Escape}");
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(trigger);
  });

  it("returns focus to the trigger after Cancel", async () => {
    const { user, trigger } = setup();
    await user.click(trigger);
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(trigger);
  });

  it("runs the action once, closes, and returns focus", async () => {
    const onConfirm = vi.fn().mockResolvedValue(undefined);
    const { user, trigger } = setup(onConfirm);
    await user.click(trigger);
    await user.click(screen.getByRole("button", { name: "Publish" }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("dialog")).toBeNull();
    expect(document.activeElement).toBe(trigger);
  });

  it("stays open and cannot be dismissed while the action is pending", async () => {
    let resolve: () => void = () => undefined;
    const onConfirm = vi.fn(() => new Promise<void>((done) => (resolve = done)));
    const { user, trigger } = setup(onConfirm);
    await user.click(trigger);
    await user.click(screen.getByRole("button", { name: "Publish" }));
    expect(screen.getByRole("button", { name: "Publish" }).getAttribute("aria-disabled")).toBe("true");
    await user.click(screen.getByRole("button", { name: "Publish" }));
    expect(onConfirm).toHaveBeenCalledTimes(1);
    await user.keyboard("{Escape}");
    expect(screen.getByRole("dialog")).toBeTruthy();
    await act(async () => resolve());
    expect(screen.queryByRole("dialog")).toBeNull();
    // Radix restores focus on the next task after unmount.
    await waitFor(() => expect(document.activeElement).toBe(trigger));
  });

  it("stays open when the action fails", async () => {
    const onConfirm = vi.fn().mockRejectedValue(new Error("boom"));
    const { user, trigger } = setup(onConfirm);
    await user.click(trigger);
    await user.click(screen.getByRole("button", { name: "Publish" }));
    expect(screen.getByRole("dialog")).toBeTruthy();
  });
});

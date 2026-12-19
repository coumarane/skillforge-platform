import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { StaffInvite } from "./staff-invite";

afterEach(() => {
  cleanup();
  sessionStorage.removeItem("sf_staff_invite");
  window.history.replaceState(null, "", "/");
});

describe("StaffInvite", () => {
  it("posts the invitation token in the body and strips it from the address bar", async () => {
    const user = userEvent.setup();
    window.history.replaceState(null, "", "/staff/invite?token=secret-invite-token");
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ authorizationUrl: "https://idp.example/auth" }), { status: 200 }),
    );
    const navigate = vi.fn();

    render(<StaffInvite navigate={navigate} />);
    await waitFor(() => expect(window.location.search).toBe(""));
    await user.click(await screen.findByRole("button", { name: "Continue to sign in" }));

    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    const [, init] = fetchMock.mock.calls[0] ?? [];
    expect(fetchMock.mock.calls[0]?.[0]).toBe("/api/v1/auth/login:invitation");
    expect(init?.method).toBe("POST");
    expect(init?.body).toBe(JSON.stringify({ token: "secret-invite-token" }));
    expect(navigate).toHaveBeenCalledWith("https://idp.example/auth");
  });

  it("keeps the invitation usable after the address bar is stripped and the view remounts", async () => {
    window.history.replaceState(null, "", "/staff/invite?token=secret-invite-token");
    const first = render(<StaffInvite />);
    await waitFor(() => expect(window.location.search).toBe(""));
    first.unmount();

    render(<StaffInvite />);
    expect(await screen.findByRole("button", { name: "Continue to sign in" })).toBeTruthy();
  });

  it("refuses a link with no token", async () => {
    window.history.replaceState(null, "", "/staff/invite");
    render(<StaffInvite />);
    expect(await screen.findByText("This invitation link is incomplete.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Continue to sign in" })).toBeNull();
  });
});

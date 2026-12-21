import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { SignIn } from "./sign-in";

afterEach(cleanup);

describe("SignIn", () => {
  it("explains a re-authentication the identity provider did not perform", () => {
    render(<SignIn error="reauthentication_failed" />);
    expect(
      screen.getByText(/did not ask for your credentials again/),
    ).toBeTruthy();
  });

  it("falls back to a generic message for an unknown code", () => {
    render(<SignIn error="something_new" />);
    expect(
      screen.getByText(/identity provider reported an error/),
    ).toBeTruthy();
  });
});

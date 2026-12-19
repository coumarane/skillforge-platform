// @vitest-environment node
import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";
import { config, proxy } from "./proxy";

function request(path: string, cookie?: string) {
  return new NextRequest(new URL(path, "http://localhost:3000"), cookie ? { headers: { cookie } } : undefined);
}

describe("proxy", () => {
  it("sends a staff page without a session to sign-in and remembers where the user was going", () => {
    const response = proxy(request("/orgs/acme/events?status=open"));
    expect(response.status).toBe(307);
    const location = new URL(response.headers.get("location") ?? "");
    expect(location.pathname).toBe("/sign-in");
    expect(location.searchParams.get("returnTo")).toBe("/orgs/acme/events?status=open");
  });

  it("carries a sign-in error from the root to the sign-in page", () => {
    const location = new URL(proxy(request("/?login_error=expired")).headers.get("location") ?? "");
    expect(location.pathname).toBe("/sign-in");
    expect(location.searchParams.get("login_error")).toBe("expired");
    expect(location.searchParams.has("returnTo")).toBe(false);
  });

  it("lets a request with a session cookie through; the API still decides", () => {
    const response = proxy(request("/orgs/acme", "sf_session=opaque"));
    expect(response.headers.get("location")).toBeNull();
    expect(response.headers.get("x-middleware-next")).toBe("1");
  });

  it("runs only on the entry point and staff pages", () => {
    expect(config.matcher).toEqual(["/", "/orgs/:path*"]);
  });
});

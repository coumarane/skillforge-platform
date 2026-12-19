import { type NextRequest, NextResponse } from "next/server";

// Kept in step with SESSION_COOKIE in apps/api/src/skillforge/main.py.
const SESSION_COOKIE = "sf_session";

/**
 * Sends a browser with no session cookie to sign-in before any staff page renders.
 *
 * A cookie being present proves nothing: the shell still calls GET /api/v1/me, and the API
 * authorizes every request. This only spares a signed-out visitor a flash of the shell.
 */
export function proxy(request: NextRequest) {
  if (request.cookies.has(SESSION_COOKIE)) return NextResponse.next();
  const { pathname, search } = request.nextUrl;
  const target = new URL("/sign-in", request.url);
  if (pathname === "/") {
    const loginError = request.nextUrl.searchParams.get("login_error");
    if (loginError) target.searchParams.set("login_error", loginError);
  } else {
    target.searchParams.set("returnTo", pathname + search);
  }
  return NextResponse.redirect(target);
}

export const config = {
  matcher: ["/", "/orgs/:path*"],
};

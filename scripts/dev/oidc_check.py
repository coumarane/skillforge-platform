"""Standard-library sign-in check against a running environment's real Keycloak.

Drives the same redirects a browser follows: web -> API login -> Keycloak form ->
callback -> session cookie -> /me -> logout. Cookies are tracked per host by
hand because http.cookiejar refuses Secure cookies on loopback HTTP, which
browsers accept.
"""

import html
import json
import re
import urllib.error
import urllib.parse
import urllib.request


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Browser:
    def __init__(self):
        self.opener = urllib.request.build_opener(_NoRedirect)
        self.cookies = {}

    def request(self, url, data=None, headers=None):
        host = urllib.parse.urlsplit(url).netloc
        jar = self.cookies.setdefault(host, {})
        request = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode() if data is not None else None, headers=dict(headers or {}))
        if jar:
            request.add_header("Cookie", "; ".join(f"{k}={v}" for k, v in jar.items()))
        try:
            response = self.opener.open(request, timeout=60)
        except urllib.error.HTTPError as error:
            response = error
        for header in response.headers.get_all("Set-Cookie") or []:
            name, _, rest = header.partition("=")
            value = rest.split(";", 1)[0]
            if "max-age=0" in header.lower() or "expires=thu, 01 jan 1970" in header.lower():
                jar.pop(name.strip(), None)
            else:
                jar[name.strip()] = value
        return response.status, response.headers, response.read().decode("utf-8", "replace")


def _form_action(text):
    tag = re.search(r'<form[^>]*id="kc-form-login"[^>]*>', text)
    if not tag:
        raise AssertionError("Keycloak login form not found")
    return html.unescape(re.search(r'action="([^"]+)"', tag.group(0)).group(1))


def check_sign_in(web, issuer, email, password):
    browser = Browser()
    status, _, _ = browser.request(web + "/api/v1/me")
    assert status == 401, status
    status, headers, _ = browser.request(web + "/api/v1/auth/login?returnTo=%2F")
    assert status == 302, status
    location = headers["Location"]
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(location).query)
    assert location.startswith(issuer + "/protocol/openid-connect/auth"), location
    assert query["code_challenge_method"] == ["S256"] and query["redirect_uri"] == [web + "/api/v1/auth/callback"]
    status, _, page = browser.request(location)
    assert status == 200, status
    status, headers, page = browser.request(_form_action(page), {"username": email, "password": "wrong-" + password})
    assert "Location" not in headers and "kc-form-login" in page, "wrong password must stay on Keycloak"
    status, headers, _ = browser.request(_form_action(page), {"username": email, "password": password})
    assert status == 302 and headers["Location"].startswith(web + "/api/v1/auth/callback"), (status, headers.get("Location"))
    status, headers, _ = browser.request(headers["Location"])
    assert status == 302 and headers["Location"] == "/", (status, headers.get("Location"))
    web_host = urllib.parse.urlsplit(web).netloc
    session_cookie = next(h for h in headers.get_all("Set-Cookie") if h.startswith("sf_session="))
    assert "HttpOnly" in session_cookie and "eyJ" not in session_cookie
    status, _, body = browser.request(web + "/api/v1/me")
    assert status == 200 and json.loads(body)["email"] == email, (status, body)
    csrf = urllib.parse.unquote(browser.cookies[web_host]["sf_csrf"])
    old_session = browser.cookies[web_host]["sf_session"]
    status, _, body = browser.request(web + "/api/v1/auth/logout", data={}, headers={"x-csrf-token": csrf})
    assert status == 200 and json.loads(body)["logoutUrl"].startswith(issuer), (status, body)
    browser.cookies[web_host]["sf_session"] = old_session
    status, _, _ = browser.request(web + "/api/v1/me")
    assert status == 401, "revoked session must be rejected"
    return "sign-in, session, logout and revocation verified for " + email


def _otp_form_action(text):
    tag = re.search(r'<form[^>]*id="kc-otp-login-form"[^>]*>', text)
    if not tag:
        raise AssertionError("Keycloak one-time code form not found")
    return html.unescape(re.search(r'action="([^"]+)"', tag.group(0)).group(1))


def check_platform_sign_in(web, issuer, email, password, code):
    """Password alone stops at the one-time code form; with the code the session holds platform permissions."""
    browser = Browser()
    status, headers, _ = browser.request(web + "/api/v1/auth/login?returnTo=%2F")
    assert status == 302, status
    status, _, page = browser.request(headers["Location"])
    assert status == 200, status
    status, headers, page = browser.request(_form_action(page), {"username": email, "password": password})
    assert "Location" not in headers and "kc-otp-login-form" in page, "password alone must not finish platform sign-in"
    action = _otp_form_action(page)
    status, headers, page = browser.request(action, {"otp": "000000" if code() != "000000" else "111111"})
    assert "Location" not in headers, "a wrong one-time code must not finish sign-in"
    status, headers, _ = browser.request(_otp_form_action(page), {"otp": code()})
    assert status == 302 and headers["Location"].startswith(web + "/api/v1/auth/callback"), (status, headers.get("Location"))
    status, headers, _ = browser.request(headers["Location"])
    assert status == 302 and headers["Location"] == "/", (status, headers.get("Location"))
    status, _, body = browser.request(web + "/api/v1/me")
    me = json.loads(body)
    assert status == 200 and {"platform.organizations.manage", "platform.audit.read"} <= set(me["permissions"]), (status, body)
    return "platform sign-in with password and one-time code verified for " + email


def _platform_login(browser, web, email, password, code, *, reauthenticate=False, provider_session=False):
    """One sign-in round trip. With provider_session, Keycloak's own session answers without a form."""
    status, headers, _ = browser.request(web + "/api/v1/auth/login?returnTo=%2F" + ("&reauthenticate=true" if reauthenticate else ""))
    assert status == 302, status
    location = headers["Location"]
    query = urllib.parse.parse_qs(urllib.parse.urlsplit(location).query)
    if reauthenticate:
        assert query.get("prompt") == ["login"] and query.get("max_age") == ["0"], location
    status, headers, page = browser.request(location)
    if provider_session:
        assert status == 302 and headers["Location"].startswith(web + "/api/v1/auth/callback"), "Keycloak session should sign in silently"
    else:
        assert status == 200 and "kc-form-login" in page, "Keycloak must ask for the password"
        status, headers, page = browser.request(_form_action(page), {"username": email, "password": password})
        assert "Location" not in headers and "kc-otp-login-form" in page, "the one-time code must be asked again"
        status, headers, _ = browser.request(_otp_form_action(page), {"otp": code()})
        assert status == 302 and headers["Location"].startswith(web + "/api/v1/auth/callback"), (status, headers.get("Location"))
    status, headers, _ = browser.request(headers["Location"])
    assert status == 302 and headers["Location"] == "/", (status, headers.get("Location"))
    web_host = urllib.parse.urlsplit(web).netloc
    status, _, body = browser.request(web + "/api/v1/me")
    assert status == 200, (status, body)
    return browser.cookies[web_host]["sf_session"], json.loads(body)


def check_platform_reauthentication(web, issuer, email, password, code, wait=None):
    """Keycloak's session reuse, forced re-authentication and session replacement for a platform administrator (#246).

    A second ordinary sign-in is answered by Keycloak's own session and keeps the first auth_time, so it does not
    refresh the recent-second-factor window. A re-authentication asks for the password and the one-time code again,
    moves auth_time forward, and revokes the session it replaces. Keycloak tokens never reach the browser.
    """
    import time

    wait = wait or time.sleep

    def next_code_window():
        # Keycloak refuses a one-time code it has already accepted, so wait for the next 30-second code.
        current = code()
        deadline = time.monotonic() + 35
        while code() == current and time.monotonic() < deadline:
            wait(1)

    browser = Browser()
    next_code_window()
    web_host = urllib.parse.urlsplit(web).netloc
    first_session, first = _platform_login(browser, web, email, password, code)
    access = first["platformAccess"]
    assert access and access["expiresAt"] and access["recentAuthenticationUntil"], first
    assert not any(value.startswith("eyJ") for value in browser.cookies[web_host].values()), "provider tokens must not reach the browser"
    second_session, second = _platform_login(browser, web, email, password, code, provider_session=True)
    assert second["platformAccess"]["recentAuthenticationUntil"] == access["recentAuthenticationUntil"], "silent sign-in must keep auth_time"
    assert second["platformAccess"]["expiresAt"] == access["expiresAt"], "silent sign-in must not extend platform access"
    next_code_window()
    third_session, third = _platform_login(browser, web, email, password, code, reauthenticate=True)
    assert third["platformAccess"]["recentAuthenticationUntil"] > access["recentAuthenticationUntil"], "re-authentication must move auth_time"
    for replaced in (first_session, second_session):
        browser.cookies[web_host]["sf_session"] = replaced
        status, _, _ = browser.request(web + "/api/v1/me")
        assert status == 401, "a replaced session must be revoked"
    browser.cookies[web_host]["sf_session"] = third_session
    status, _, _ = browser.request(web + "/api/v1/me")
    assert status == 200
    return "platform re-authentication verified for " + email + ": silent provider sign-in keeps auth_time, prompt=login asks for both factors"

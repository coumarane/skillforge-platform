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

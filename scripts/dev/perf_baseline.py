#!/usr/bin/env python3
"""Local latency baseline for Phase 1 hot paths. Not a production capacity claim.

Runs against the API of a stack started with `environment.py start` and `environment.py serve`. Staff sign in through
the real Keycloak form; candidates redeem invitation tokens, which the API returns only in the local environment.
Requests are sequential from one client, so the numbers are single-user latency on a warm local control plane.

Usage: python3.13 scripts/dev/perf_baseline.py --api http://127.0.0.1:PORT --web http://127.0.0.1:PORT
"""

import argparse
import json
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import environment as env
import oidc_check

# SRS NFR-PERF-001: p95 under 300 ms for ordinary CRUD reads on a warm control plane. Writes have no SRS target;
# they are reported against the same figure for reference only.
READ_P95_MS = 300.0
REDEEM_PER_MINUTE = 10


class Client:
    """JSON over urllib with one cookie jar. Secure cookies on loopback HTTP are kept, as a browser keeps them."""

    def __init__(self, base, cookies=None):
        self.base = base
        self.cookies = dict(cookies or {})
        self.opener = urllib.request.build_opener(oidc_check._NoRedirect)

    def call(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(self.base + path, data=data, method=method)
        request.add_header("accept", "application/json")
        if data is not None:
            request.add_header("content-type", "application/json")
        if self.cookies:
            request.add_header("cookie", "; ".join(f"{k}={v}" for k, v in self.cookies.items()))
        if "sf_csrf" in self.cookies and method != "GET":
            request.add_header("x-csrf-token", urllib.parse.unquote(self.cookies["sf_csrf"]))
        started = time.perf_counter()
        try:
            response = self.opener.open(request, timeout=30)
        except urllib.error.HTTPError as error:
            response = error
        payload = response.read()
        elapsed = (time.perf_counter() - started) * 1000
        for header in response.headers.get_all("Set-Cookie") or []:
            name, _, rest = header.partition("=")
            self.cookies[name.strip()] = rest.split(";", 1)[0]
        parsed = json.loads(payload) if payload and response.headers.get("content-type", "").startswith("application/") else None
        return response.status, parsed, elapsed

    def ok(self, method, path, body=None):
        status, parsed, elapsed = self.call(method, path, body)
        if status >= 400:
            raise RuntimeError(f"{method} {path} returned {status}: {parsed}")
        return parsed, elapsed


def staff(api, web, issuer, email, password):
    """Sign in through Keycloak exactly as a browser would, then talk to the API directly with the session cookie."""
    browser = oidc_check.Browser()
    status, headers, _ = browser.request(web + "/api/v1/auth/login?returnTo=%2F")
    assert status == 302, status
    assert headers["Location"].startswith(issuer), headers["Location"]
    status, _, page = browser.request(headers["Location"])
    status, headers, _ = browser.request(oidc_check._form_action(page), {"username": email, "password": password})
    assert status == 302, f"Keycloak refused {email}: {status}"
    status, headers, _ = browser.request(headers["Location"])
    assert status == 302, status
    return Client(api, browser.cookies[urllib.parse.urlsplit(web).netloc])


def summarize(name, samples, target_ms, kind):
    ordered = sorted(samples)
    p95 = ordered[max(0, round(0.95 * len(ordered)) - 1)]
    result = {
        "path": name,
        "kind": kind,
        "samples": len(samples),
        "p50Ms": round(statistics.median(ordered), 1),
        "p95Ms": round(p95, 1),
        "maxMs": round(ordered[-1], 1),
        "targetMs": target_ms,
        "status": "pass" if p95 <= target_ms else "fail",
    }
    if kind == "write":
        result["status"] = "reference" if p95 <= target_ms else "over-reference"
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--api", required=True, help="API origin printed by environment.py serve")
    parser.add_argument("--web", required=True, help="web origin printed by environment.py serve")
    parser.add_argument("--reads", type=int, default=50, help="samples per read path")
    parser.add_argument("--attempts", type=int, default=10, help="candidate attempts (submit and scoring samples)")
    parser.add_argument("--output", type=Path, help="JSON result file (default .local/perf/<timestamp>.json)")
    args = parser.parse_args()

    identity = env.identity(env.read_state())
    password, issuer = identity["password"], identity["issuer"]
    author = staff(args.api, args.web, issuer, "author@acme.test", password)
    recruiter = staff(args.api, args.web, issuer, "recruiter@acme.test", password)
    interviewer = staff(args.api, args.web, issuer, "interviewer@acme.test", password)

    tag = uuid.uuid4().hex[:8]
    created, _ = author.ok(
        "POST",
        "/api/v1/challenges",
        {
            "slug": f"perf-{tag}",
            "type": "scenario",
            "title": f"Performance baseline {tag}",
            "instructionsMarkdown": "Describe the failure.",
            "criteria": [{"key": "clarity", "name": "Clarity", "weight": "1", "maxScore": "5"}],
        },
    )
    author.ok("POST", f"/api/v1/challenge-versions/{created['versionId']}:publish")
    now = datetime.now(UTC)
    event, _ = recruiter.ok(
        "POST",
        "/api/v1/events",
        {
            "challengeVersionId": created["versionId"],
            "title": f"Performance baseline {tag}",
            "durationSeconds": 3600,
            "windowStart": (now - timedelta(minutes=5)).isoformat(),
            "windowEnd": (now + timedelta(hours=2)).isoformat(),
        },
    )

    samples = {name: [] for name in ("session check", "candidate list", "attempt view", "draft save", "submit", "manual score")}
    for _ in range(3):
        recruiter.ok("GET", "/api/v1/me")
        recruiter.ok("GET", "/api/v1/candidates")
    for _ in range(args.reads):
        samples["session check"].append(recruiter.ok("GET", "/api/v1/me")[1])
        samples["candidate list"].append(recruiter.ok("GET", "/api/v1/candidates")[1])

    attempts = []
    for index in range(args.attempts):
        if index and index % REDEEM_PER_MINUTE == 0:
            print(f"waiting 61 s for the redeem rate limit ({index}/{args.attempts})", flush=True)
            time.sleep(61)
        invited, _ = recruiter.ok("POST", "/api/v1/invitations", {"eventId": event["eventId"], "email": f"perf-{tag}-{index}@example.test"})
        candidate = Client(args.api)
        candidate.ok("POST", "/api/v1/invitations:redeem", {"token": invited["token"]})
        started, _ = candidate.ok("POST", "/api/v1/attempts", {"assignmentId": invited["assignmentId"]})
        attempt_id = started["attemptId"]
        view, _ = candidate.ok("GET", f"/api/v1/attempts/{attempt_id}")
        item = view["items"][0]
        version = item["draftVersion"]
        per_attempt = max(1, args.reads // args.attempts)
        for step in range(per_attempt):
            samples["attempt view"].append(candidate.ok("GET", f"/api/v1/attempts/{attempt_id}")[1])
            saved, elapsed = candidate.ok(
                "PUT",
                f"/api/v1/attempts/{attempt_id}/items/{item['id']}/draft",
                {"draft": {"text": f"Draft {step} of the incident write-up."}, "draftVersion": version},
            )
            version = saved["draftVersion"]
            samples["draft save"].append(elapsed)
        samples["submit"].append(candidate.ok("POST", f"/api/v1/attempts/{attempt_id}:submit")[1])
        attempts.append((attempt_id, item["id"]))

    for attempt_id, item_id in attempts:
        listed, _ = interviewer.ok("GET", f"/api/v1/attempts/{attempt_id}/items/{item_id}/evaluations")
        criteria = listed["criteria"]
        _, elapsed = interviewer.ok(
            "POST",
            "/api/v1/manual-reviews",
            {"attemptId": attempt_id, "itemId": item_id, "criterionId": criteria[0]["id"], "score": "3", "comments": "Baseline."},
        )
        samples["manual score"].append(elapsed)

    kinds = {"session check": "read", "candidate list": "read", "attempt view": "read"}
    results = [summarize(name, values, READ_P95_MS, kinds.get(name, "write")) for name, values in samples.items()]
    report = {
        "recordedAt": datetime.now(UTC).isoformat(timespec="seconds"),
        "scope": "single sequential client, local Docker stack, warm control plane; not a production capacity claim",
        "host": {"platform": sys.platform, "python": sys.version.split()[0]},
        "results": results,
        "notMeasured": "NFR-PERF-002 objective evaluation time; the scenario item here is scored by a person",
    }
    output = args.output or env.ROOT / ".local" / "perf" / (datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + ".json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n")
    width = max(len(row["path"]) for row in results)
    print(f"{'path'.ljust(width)}  samples   p50 ms   p95 ms   max ms  status")
    for row in results:
        print(f"{row['path'].ljust(width)}  {row['samples']:>7}  {row['p50Ms']:>7}  {row['p95Ms']:>7}  {row['maxMs']:>7}  {row['status']}")
    print(f"written to {output}")
    failed = [row["path"] for row in results if row["status"] == "fail"]
    if failed:
        print("over target: " + ", ".join(failed))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

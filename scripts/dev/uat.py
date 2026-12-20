#!/usr/bin/env python3
"""One command for owner acceptance testing: an isolated local stack with synthetic demonstration data.

Starts this worktree's environment if needed, runs `serve`, then creates data through the public API as the seeded
staff accounts would: two published challenges, an assessment template, an open event, and four synthetic candidates
at different stages (report published, awaiting manual scoring, in progress, invited and not started). Every name and
address is invented and uses the reserved .example.test domain. Ctrl-C stops the servers; the containers keep running
until `environment.py stop`. Reset: `python3.13 scripts/dev/environment.py cleanup`, then run this script again.

Usage: python3.13 scripts/dev/uat.py
"""

import re
import subprocess
import sys
import time
import urllib.request
import uuid
from datetime import UTC, datetime, timedelta

import environment as env
from perf_baseline import Client, staff

CANDIDATES = [
    ("Morgan Example", "published"),
    ("Sam Placeholder", "awaiting scoring"),
    ("Alex Sample", "in progress"),
    ("Jordan Fictional", "not started"),
]


def wait_for_urls(log_path, process, timeout=300):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        content = log_path.read_text() if log_path.exists() else ""
        api = re.search(r"^API: (http://127\.0\.0\.1:\d+)", content, re.M)
        web = re.search(r"^Web: (http://127\.0\.0\.1:\d+)", content, re.M)
        if api and web:
            for _ in range(100):
                try:
                    with urllib.request.urlopen(web[1] + "/sign-in", timeout=30) as response:
                        if response.status == 200:
                            return api[1], web[1]
                except OSError:
                    pass
                time.sleep(3)
        if process.poll() is not None:
            break
        time.sleep(1)
    print(log_path.read_text()[-4000:] if log_path.exists() else "", file=sys.stderr)
    raise RuntimeError("servers did not start; see the log above")


def until_ok(attempt, timeout=60):
    """Retry a call that waits on the worker (evaluation before publication)."""
    deadline = time.monotonic() + timeout
    while True:
        try:
            return attempt()
        except RuntimeError:
            if time.monotonic() > deadline:
                raise
            time.sleep(1)


def seed(api, web, issuer, password):
    author = staff(api, web, issuer, "author@acme.test", password)
    recruiter = staff(api, web, issuer, "recruiter@acme.test", password)
    interviewer = staff(api, web, issuer, "interviewer@acme.test", password)
    tag = uuid.uuid4().hex[:6]

    choice, _ = author.ok(
        "POST",
        "/api/v1/challenges",
        {
            "slug": f"uat-http-{tag}",
            "type": "single_choice",
            "title": "HTTP status for a missing resource",
            "instructionsMarkdown": "Which status code should an API return when the **resource does not exist**?",
            "options": [
                {"id": "a", "markdown": "404 Not Found"},
                {"id": "b", "markdown": "500 Internal Server Error"},
                {"id": "c", "markdown": "200 OK with an empty body"},
            ],
            "correctOptionIds": ["a"],
        },
    )
    scenario, _ = author.ok(
        "POST",
        "/api/v1/challenges",
        {
            "slug": f"uat-incident-{tag}",
            "type": "scenario",
            "title": "Incident write-up",
            "instructionsMarkdown": "A deploy doubled the error rate for ten minutes. Describe how you would find the cause and roll back.",
            "criteria": [
                {"key": "diagnosis", "name": "Diagnosis", "weight": "2", "maxScore": "5"},
                {"key": "communication", "name": "Communication", "weight": "1", "maxScore": "5"},
            ],
        },
    )
    for version in (choice["versionId"], scenario["versionId"]):
        author.ok("POST", f"/api/v1/challenge-versions/{version}:publish")

    template, _ = recruiter.ok("POST", "/api/v1/assessments", {"title": "Backend screen (UAT)", "durationSeconds": 3600, "randomizeOrder": False})
    recruiter.ok("POST", f"/api/v1/assessments/{template['id']}/items", {"challengeVersionId": choice["versionId"], "weight": 1})
    recruiter.ok("POST", f"/api/v1/assessments/{template['id']}/items", {"challengeVersionId": scenario["versionId"], "weight": 2})
    now = datetime.now(UTC)
    event, _ = recruiter.ok(
        "POST",
        "/api/v1/events",
        {
            "assessmentId": template["id"],
            "title": "Backend screen, December (UAT)",
            "windowStart": (now - timedelta(minutes=5)).isoformat(),
            "windowEnd": (now + timedelta(days=7)).isoformat(),
        },
    )

    links = {}
    for name, stage in CANDIDATES:
        email = name.lower().replace(" ", ".") + "@example.test"
        invited, _ = recruiter.ok("POST", "/api/v1/invitations", {"eventId": event["eventId"], "email": email, "displayName": name})
        if stage == "not started":
            links[name] = web + "/exam/invite?token=" + invited["token"]
            continue
        candidate = Client(api)
        candidate.ok("POST", "/api/v1/invitations:redeem", {"token": invited["token"]})
        started, _ = candidate.ok("POST", "/api/v1/attempts", {"assignmentId": invited["assignmentId"]})
        attempt_id = started["attemptId"]
        view, _ = candidate.ok("GET", f"/api/v1/attempts/{attempt_id}")
        for item in view["items"]:
            if item["type"] == "single_choice":
                draft = {"optionId": "a"}
            else:
                draft = {"text": "Compare the deploy time with the error graph, check the changed config, roll back, then post a short status update."}
            candidate.ok("PUT", f"/api/v1/attempts/{attempt_id}/items/{item['id']}/draft", {"draft": draft, "draftVersion": item["draftVersion"]})
            if stage == "in progress":
                break
        if stage == "in progress":
            continue
        candidate.ok("POST", f"/api/v1/attempts/{attempt_id}:submit")
        if stage == "published":
            item = next(item for item in view["items"] if item["type"] == "scenario")
            listed, _ = interviewer.ok("GET", f"/api/v1/attempts/{attempt_id}/items/{item['id']}/evaluations")
            for criterion, score in zip(listed["criteria"], ("4", "3"), strict=False):
                interviewer.ok(
                    "POST",
                    "/api/v1/manual-reviews",
                    {"attemptId": attempt_id, "itemId": item["id"], "criterionId": criterion["id"], "score": score, "comments": "Clear rollback plan."},
                )
            until_ok(lambda attempt_id=attempt_id: recruiter.ok("POST", f"/api/v1/attempts/{attempt_id}/report:publish"))
    return links


def main():
    try:
        state = env.read_state()
    except FileNotFoundError:
        state = env.start()
    env.health(state)
    log_path = env.ROOT / ".local" / "uat-serve.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("w") as log:
        server = subprocess.Popen([sys.executable, str(env.ROOT / "scripts/dev/environment.py"), "serve"], stdout=log, stderr=subprocess.STDOUT)
    try:
        api, web = wait_for_urls(log_path, server)
        identity = env.identity(state)
        links = seed(api, web, identity["issuer"], identity["password"])
        print("\nSkillForge UAT environment is ready (synthetic data only).")
        print(f"  Web:     {web}")
        print(f"  Mailpit: http://{env.endpoints(state)['mailpit:8025']}")
        print("  Staff accounts: python3.13 scripts/dev/environment.py accounts")
        print("  Candidates in 'Backend screen, December (UAT)':")
        for name, stage in CANDIDATES:
            print(f"    {name}: {stage}")
        for name, link in links.items():
            print(f"  Exam link for {name} (single use): {link}")
        print("  Checklist: docs/operations/UAT_ACCEPTANCE_CHECKLIST.md")
        print("Ctrl-C stops the servers. Reset: python3.13 scripts/dev/environment.py cleanup", flush=True)
        server.wait()
    except KeyboardInterrupt:
        pass
    finally:
        if server.poll() is None:
            server.terminate()
            try:
                server.wait(timeout=20)
            except subprocess.TimeoutExpired:
                server.kill()


if __name__ == "__main__":
    main()

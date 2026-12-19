#!/usr/bin/env python3
"""Owner-only tool: record, replace or release the assignment block of one issue.

Agents never run this for themselves (docs/agents/WORKFLOW.md). It writes the
block where manage.py reads it, the issue body, keeps previous blocks in a
history block, and re-checks the result with manage.py's own validator.
"""

import argparse
import datetime
import importlib.util
import json
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path

_spec = importlib.util.spec_from_file_location("manage", Path(__file__).with_name("manage.py"))
manage = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(manage)

REPOSITORY = manage.REPOSITORY
AGENTS = ("claude-code", "cursor", "codex")
BLOCK = re.compile(r"```skillforge-assignment\s*\n(.*?)\n```", re.DOTALL)
HISTORY = re.compile(r"```skillforge-assignment-history\s*\n(.*?)\n```", re.DOTALL)
SECTION = "## Assignment"


def gh(*args, payload=None):
    return subprocess.run(
        ("gh", *args),
        input=None if payload is None else json.dumps(payload),
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def fetch(issue):
    document = json.loads(gh("api", f"repos/{REPOSITORY}/issues/{issue}"))
    if "pull_request" in document:
        raise ValueError("expected an issue, not a pull request")
    if document.get("number") != issue:
        raise ValueError("unexpected issue number in response")
    return document


def current_block(body):
    blocks = BLOCK.findall(body)
    if len(blocks) > 1:
        raise ValueError("more than one assignment block; reconcile the issue by hand")
    if not blocks:
        return None
    data = json.loads(blocks[0])
    if data.get("repository") != REPOSITORY:
        raise ValueError("existing block names another repository")
    return data


def history_entries(body):
    found = HISTORY.findall(body)
    if len(found) > 1:
        raise ValueError("more than one assignment history block; reconcile the issue by hand")
    return [json.loads(line) for line in found[0].splitlines() if line.strip()] if found else []


def render(block):
    return "```skillforge-assignment\n" + json.dumps(block, separators=(",", ":")) + "\n```"


def render_history(entries):
    lines = "\n".join(json.dumps(e, separators=(",", ":"), sort_keys=True) for e in entries)
    return "```skillforge-assignment-history\n" + lines + "\n```"


def plan(body, issue, operator, agent, session, release, replace, now):
    """Return (new_body, new_block, previous_block). Pure, so it is unit tested."""
    body = body or ""
    previous = current_block(body)
    history = history_entries(body)
    if release:
        if previous is None or previous["state"] != "active":
            raise ValueError("no active assignment to release")
        if previous["agent"] != agent:
            raise ValueError(f"active assignment belongs to {previous['agent']}, not {agent}")
        block = dict(previous, state="released")
    else:
        if previous is not None and previous["state"] == "active":
            if previous["agent"] == agent and not replace:
                raise ValueError(f"{agent} already holds an active session; pass --replace to rotate it")
            if not replace:
                raise ValueError(f"{previous['agent']} holds an active session; pass --replace after it has stopped")
        if previous is not None and previous.get("session") == session:
            raise ValueError("new session must differ from the previous one")
        block = dict(
            repository=REPOSITORY,
            issue=issue,
            operator=operator,
            agent=agent,
            session=session,
            state="active",
        )
    if previous is not None and not release:
        history.append(dict(previous, state="released", superseded_at=now, superseded_by=session))
    text = BLOCK.sub(lambda _: render(block), body) if previous is not None else body
    if previous is None:
        text = text.rstrip() + f"\n\n{SECTION}\n\n" + render(block) + "\n"
    if history:
        if HISTORY.search(text):
            text = HISTORY.sub(lambda _: render_history(history), text)
        else:
            text = text.replace(render(block), render(block) + "\n\nPrevious assignments:\n\n" + render_history(history), 1)
    if len(BLOCK.findall(text)) != 1:
        raise ValueError("planned body would not hold exactly one assignment block")
    return text, block, previous


def local_reservation(issue):
    record = Path("/tmp") / f"skillforge-coordination-{os.getuid()}" / f"{issue}.json"
    return json.loads(record.read_text()) if record.exists() else None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("issue", type=int)
    parser.add_argument("--agent", required=True, choices=AGENTS)
    parser.add_argument("--operator", default="coumarane")
    parser.add_argument("--session", help="UUID; generated when omitted")
    parser.add_argument("--replace", action="store_true", help="supersede an active session (stop it first)")
    parser.add_argument("--release", action="store_true", help="mark the agent's active session released")
    parser.add_argument("--dry-run", action="store_true", help="show the change, write nothing")
    args = parser.parse_args()
    if args.issue < 1:
        parser.error("positive issue number required")
    if args.release and (args.session or args.replace):
        parser.error("--release takes no --session or --replace")

    root = Path(manage.run("git", "rev-parse", "--show-toplevel")).resolve()
    manage.repository(root)
    document = fetch(args.issue)
    if document.get("state") != "open" and not args.release:
        raise ValueError("issue is not open")
    assignees = [a["login"] for a in document.get("assignees", [])]
    if assignees not in ([], [args.operator]):
        raise ValueError("issue is assigned to someone other than the operator")

    session = args.session or str(uuid.uuid4())
    uuid.UUID(session)
    now = datetime.datetime.now(datetime.UTC).replace(microsecond=0).isoformat()
    body, block, previous = plan(document.get("body"), args.issue, args.operator, args.agent, session, args.release, args.replace, now)

    # Facts the owner must weigh before superseding a session.
    reservation = local_reservation(args.issue)
    branches = manage.issue_branches(root, args.issue)
    if previous is not None and previous["state"] == "active" and not args.release:
        if reservation and reservation.get("session") == previous["session"]:
            raise ValueError(f"the previous session still has a worktree at {reservation['path']}; remove it before reassigning")
    print(f"repository: {REPOSITORY}  issue: #{args.issue} ({document.get('state')})  title: {document.get('title')}")
    print(f"assignees: {assignees or 'none'} -> [{args.operator}]")
    print(f"previous: {json.dumps(previous) if previous else 'none'}")
    print(f"new:      {json.dumps(block)}")
    print(f"local reservation on this machine: {json.dumps(reservation) if reservation else 'none'}")
    print(f"issue branches (local and remote-tracking): {branches or 'none'}")
    print("other machines: not visible here; confirm the previous session has stopped")
    if args.dry_run:
        print("dry run: nothing written")
        return

    # Refuse if the issue changed between reading and writing.
    if fetch(args.issue).get("body") != document.get("body"):
        raise ValueError("issue body changed while planning; run again")
    gh(
        "api",
        "-X",
        "PATCH",
        f"repos/{REPOSITORY}/issues/{args.issue}",
        "--input",
        "-",
        payload=dict(body=body, assignees=[args.operator]),
    )
    verb = "released" if args.release else "assigned"
    gh(
        "api",
        "-X",
        "POST",
        f"repos/{REPOSITORY}/issues/{args.issue}/comments",
        "--input",
        "-",
        payload=dict(body=f"Assignment {verb} by @{args.operator}: `{block['agent']}` session `{block['session']}` is now `{block['state']}`."),
    )
    manage.assignment(fetch(args.issue), args.issue, args.operator, block["agent"], block["session"], block["state"])
    print(f"verified: #{args.issue} {block['agent']} session {block['session']} {block['state']}")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError, KeyError, json.JSONDecodeError) as error:
        detail = error if isinstance(error, (ValueError, KeyError)) else "GitHub or git call failed"
        sys.exit(f"assignment refused: {type(error).__name__}: {detail}")

#!/usr/bin/env python3
"""Human assignment validation plus a machine-local, atomic issue reservation."""

import argparse
import contextlib
import fcntl
import json
import os
import re
import stat
import subprocess
from pathlib import Path
from uuid import UUID

REPOSITORY = "coumarane/skillforge-platform"


def run(*args, cwd=None):
    return subprocess.check_output(args, cwd=cwd, text=True, stderr=subprocess.PIPE).strip()


def repository(root):
    origin = run("git", "remote", "get-url", "origin", cwd=root)
    if origin not in (
        f"https://github.com/{REPOSITORY}.git",
        f"https://github.com/{REPOSITORY}",
        f"git@github.com:{REPOSITORY}.git",
    ):
        raise ValueError("unexpected repository origin")


def assignment(document, issue, operator, agent, session, state="active"):
    UUID(session)
    if document.get("number") != issue or document.get("state") not in (("open", "closed") if state == "released" else ("open",)):
        raise ValueError("issue missing or closed")
    if [a["login"] for a in document.get("assignees", [])] != [operator]:
        raise ValueError("expected exactly the approved human assignee")
    blocks = re.findall(
        r"```skillforge-assignment\s*\n(.*?)\n```",
        document.get("body") or "",
        re.DOTALL,
    )
    if len(blocks) != 1:
        raise ValueError("exactly one human-approved assignment block is required")
    expected = dict(
        repository=REPOSITORY,
        issue=issue,
        operator=operator,
        agent=agent,
        session=session,
        state=state,
    )
    if json.loads(blocks[0]) != expected:
        raise ValueError("assignment does not match the authorized agent session")
    return expected


def verify(root, args, state="active"):
    repository(root)
    document = json.loads(run("gh", "api", f"repos/{REPOSITORY}/issues/{args.issue}"))
    if "pull_request" in document:
        raise ValueError("expected an issue, not a pull request")
    return assignment(document, args.issue, args.operator, args.agent, args.session, state)


def lock_directory():
    directory = Path("/tmp") / f"skillforge-coordination-{os.getuid()}"
    directory.mkdir(mode=0o700, exist_ok=True)
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
        raise ValueError("unsafe local coordination directory")
    return directory


@contextlib.contextmanager
def issue_lock(directory, issue):
    # Never unlink the lock inode: all waiters must lock the same inode.
    fd = os.open(directory / f"{issue}.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield directory / f"{issue}.json"
    finally:
        os.close(fd)


def issue_branches(root, issue):
    branches = run(
        "git",
        "for-each-ref",
        "--format=%(refname:short)",
        "refs/heads",
        "refs/remotes",
        cwd=root,
    ).splitlines()
    return [b for b in branches if re.search(rf"(?:^|/)(?:feat|fix|docs|chore|refactor)/{issue}-", b)]


def worktrees(root):
    entries = run("git", "worktree", "list", "--porcelain", cwd=root).split("\n\n")
    return [dict(line.split(" ", 1) if " " in line else (line, "") for line in entry.splitlines()) for entry in entries]


def create(root, args, record):
    if record.exists() or issue_branches(root, args.issue):
        raise ValueError("issue already has a reservation or branch; human reconciliation required")
    branch = f"{args.kind}/{args.issue}-{args.description}"
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", args.description):
        raise ValueError("description must be kebab-case")
    destination = root.parent / "skillforge-worktrees" / branch.replace("/", "-")
    if destination.exists():
        raise ValueError("destination already exists")
    destination.parent.mkdir(exist_ok=True)
    data = dict(
        session=args.session,
        branch=branch,
        path=str(destination.resolve()),
        repository=str(root),
    )
    # Reserve before git changes. A failure deliberately retains the reservation.
    with record.open("x") as output:
        json.dump(data, output)
    run("git", "worktree", "add", "-b", branch, str(destination), "main", cwd=root)
    print(destination)


def remove(root, args, record):
    data = json.loads(record.read_text())
    path = Path(args.path).resolve()
    if data["session"] != args.session or data["path"] != str(path):
        raise ValueError("not this session's reserved worktree")
    entries = worktrees(root)
    matching = [e for e in entries[1:] if Path(e["worktree"]).resolve() == path]
    if len(matching) != 1 or matching[0].get("branch") != "refs/heads/" + data["branch"]:
        raise ValueError("not the expected secondary worktree and branch")
    repository(path)
    if run("git", "status", "--porcelain", "--untracked-files=all", "--ignored", cwd=path):
        raise ValueError("worktree contains modified, untracked or ignored files")
    if args.delete_merged_branch:
        # Squash merges require human handling; never infer equivalence from upstream.
        run(
            "git",
            "merge-base",
            "--is-ancestor",
            data["branch"],
            "refs/heads/main",
            cwd=root,
        )
    run("git", "worktree", "remove", str(path), cwd=root)
    if args.delete_merged_branch:
        run("git", "branch", "-d", data["branch"], cwd=root)
    record.unlink()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "new", "remove"])
    parser.add_argument("issue", type=int)
    parser.add_argument("--operator", required=True)
    parser.add_argument("--agent", required=True)
    parser.add_argument("--session", required=True)
    parser.add_argument("--kind", choices=["feat", "fix", "docs", "chore", "refactor"], default="fix")
    parser.add_argument("--description", default="")
    parser.add_argument("--path")
    parser.add_argument("--delete-merged-branch", action="store_true")
    args = parser.parse_args()
    if args.issue < 1:
        parser.error("positive issue number required")
    root = Path(run("git", "rev-parse", "--show-toplevel")).resolve()
    verify(root, args, "released" if args.action == "remove" else "active")
    with issue_lock(lock_directory(), args.issue) as record:
        if args.action == "new":
            create(root, args, record)
        elif args.action == "remove":
            remove(root, args, record)
        elif record.exists():
            if json.loads(record.read_text())["session"] != args.session:
                raise ValueError("another local session owns this issue")
        elif issue_branches(root, args.issue):
            raise ValueError("existing issue branch has no verified reservation")
    print("ownership verified")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.SubprocessError, KeyError) as error:
        # Do not echo arbitrary API bodies or command output.
        raise SystemExit(f"worktree operation refused: {type(error).__name__}: {error if isinstance(error, ValueError) else 'verification failed'}") from None

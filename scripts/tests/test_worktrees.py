import importlib.util
import json
import multiprocessing
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

spec = importlib.util.spec_from_file_location("manage", Path(__file__).parents[1] / "worktrees/manage.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
SESSION = "1c05312a-846a-4084-ad2e-0e30758310c8"


def doc(**changes):
    a = dict(
        repository=m.REPOSITORY,
        issue=42,
        operator="owner",
        agent="codex",
        session=SESSION,
        state="active",
    )
    a.update(changes)
    return dict(
        number=42,
        state="open",
        assignees=[dict(login="owner")],
        body="```skillforge-assignment\n" + json.dumps(a) + "\n```",
    )


@pytest.mark.parametrize(
    "change",
    [
        dict(repository="wrong/repo"),
        dict(agent="cursor"),
        dict(session="different"),
        dict(state="released"),
    ],
)
def test_invalid_assignment(change):
    with pytest.raises(ValueError):
        m.assignment(doc(**change), 42, "owner", "codex", SESSION)


@pytest.mark.parametrize(
    "field,value",
    [("state", "closed"), ("number", 43), ("assignees", [dict(login="other")])],
)
def test_wrong_issue_or_assignee(field, value):
    d = doc()
    d[field] = value
    with pytest.raises(ValueError):
        m.assignment(d, 42, "owner", "codex", SESSION)


def test_conflicting_blocks():
    d = doc()
    d["body"] *= 2
    with pytest.raises(ValueError):
        m.assignment(d, 42, "owner", "codex", SESSION)


def test_valid_assignment():
    assert m.assignment(doc(), 42, "owner", "codex", SESSION)["session"] == SESSION


def test_api_failure():
    with (
        patch.object(m, "repository"),
        patch.object(m, "run", side_effect=subprocess.CalledProcessError(1, "gh")),
    ):
        with pytest.raises(subprocess.CalledProcessError):
            m.verify(".", SimpleNamespace(issue=42))


def claim(directory, queue):
    try:
        with m.issue_lock(Path(directory), 42):
            queue.put("acquired")
    except BlockingIOError:
        queue.put("rejected")


def test_concurrent_claim(tmp_path):
    context = multiprocessing.get_context("fork")
    queue = context.Queue()
    with m.issue_lock(tmp_path, 42):
        process = context.Process(target=claim, args=(str(tmp_path), queue))
        process.start()
        process.join(5)
        assert queue.get(timeout=2) == "rejected"
    with m.issue_lock(tmp_path, 42):
        pass


def git(root, *args):
    return m.run("git", *args, cwd=root)


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-b", "main")
    git(root, "config", "user.email", "test@example.test")
    git(root, "config", "user.name", "Test")
    git(
        root,
        "remote",
        "add",
        "origin",
        "https://github.com/coumarane/skillforge-platform.git",
    )
    (root / "file").write_text("base")
    git(root, "add", ".")
    git(root, "commit", "-m", "initial")
    return root


def test_wrong_repository(repo):
    git(repo, "remote", "set-url", "origin", "https://github.com/other/repo.git")
    with pytest.raises(ValueError):
        m.repository(repo)


def setup_tree(repo):
    path = repo.parent / "tree"
    git(repo, "worktree", "add", "-b", "fix/42-test", str(path))
    record = repo.parent / "42.json"
    record.write_text(json.dumps(dict(path=str(path), session=SESSION, branch="fix/42-test")))
    args = SimpleNamespace(path=str(path), session=SESSION, delete_merged_branch=True)
    return path, record, args


def test_duplicate_issue_branch(repo):
    git(repo, "branch", "feat/42-another")
    with pytest.raises(ValueError):
        m.create(repo, SimpleNamespace(issue=42), repo.parent / "42.json")


@pytest.mark.parametrize("kind", ["dirty", "ignored", "wrong-session", "unmerged"])
def test_unsafe_cleanup(repo, kind):
    path, record, args = setup_tree(repo)
    if kind == "dirty":
        (path / "file").write_text("dirty")
    elif kind == "ignored":
        (path / ".gitignore").write_text("private\n")
        git(path, "add", ".gitignore")
        git(path, "commit", "-m", "ignore")
        (path / "private").write_text("preserve")
    elif kind == "wrong-session":
        args.session = "wrong"
    else:
        (path / "file").write_text("new")
        git(path, "commit", "-am", "feature")
        # Upstream equal to feature still must not authorize deletion against main.
        git(repo, "branch", "upstream", "fix/42-test")
        git(repo, "branch", "--set-upstream-to=upstream", "fix/42-test")
    with pytest.raises((ValueError, subprocess.CalledProcessError)):
        m.remove(repo, args, record)
    assert path.exists() and record.exists()


def test_merged_cleanup(repo):
    path, record, args = setup_tree(repo)
    m.remove(repo, args, record)
    assert not path.exists() and not record.exists()

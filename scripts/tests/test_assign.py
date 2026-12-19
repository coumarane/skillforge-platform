import importlib.util
import json
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("assign", Path(__file__).parents[1] / "worktrees/assign.py")
a = importlib.util.module_from_spec(spec)
spec.loader.exec_module(a)
OLD = "1c05312a-846a-4084-ad2e-0e30758310c8"
NEW = "7f0e4b8e-3c1a-4d55-9a57-1f2f8d3e9b10"
NOW = "2026-12-19T00:00:00+00:00"


def block(**changes):
    data = dict(repository=a.REPOSITORY, issue=42, operator="owner", agent="claude-code", session=OLD, state="active")
    data.update(changes)
    return a.render(data)


def document(body):
    return dict(number=42, state="open", assignees=[dict(login="owner")], body=body)


def test_first_assignment_appends_a_section_the_checker_accepts():
    body, new, previous = a.plan("Issue text.", 42, "owner", "cursor", NEW, False, False, NOW)
    assert previous is None and a.SECTION in body
    assert a.manage.assignment(document(body), 42, "owner", "cursor", NEW) == new


def test_replacement_keeps_the_previous_block_as_history():
    body, _, _ = a.plan("Text\n\n" + block(), 42, "owner", "cursor", NEW, False, True, NOW)
    a.manage.assignment(document(body), 42, "owner", "cursor", NEW)
    (entry,) = a.history_entries(body)
    assert entry["session"] == OLD and entry["state"] == "released" and entry["superseded_by"] == NEW
    second, _, _ = a.plan(body, 42, "owner", "claude-code", OLD[:-1] + "9", False, True, NOW)
    assert [e["agent"] for e in a.history_entries(second)] == ["claude-code", "cursor"]
    assert len(a.BLOCK.findall(second)) == 1


@pytest.mark.parametrize("agent", ["claude-code", "cursor"])
def test_active_session_is_not_replaced_without_flag(agent):
    with pytest.raises(ValueError, match="active session"):
        a.plan(block(), 42, "owner", agent, NEW, False, False, NOW)


def test_session_must_change():
    with pytest.raises(ValueError, match="differ"):
        a.plan(block(), 42, "owner", "cursor", OLD, False, True, NOW)


def test_release_marks_the_same_session_released():
    body, new, _ = a.plan(block(), 42, "owner", "claude-code", NEW, True, False, NOW)
    assert new["session"] == OLD and new["state"] == "released"
    a.manage.assignment(document(body), 42, "owner", "claude-code", OLD, "released")
    with pytest.raises(ValueError):
        a.plan(block(), 42, "owner", "cursor", NEW, True, False, NOW)
    with pytest.raises(ValueError):
        a.plan(body, 42, "owner", "claude-code", NEW, True, False, NOW)


@pytest.mark.parametrize(
    "body",
    [
        block() + "\n" + block(),
        block(repository="other/repo"),
        "```skillforge-assignment-history\n{}\n```\n```skillforge-assignment-history\n{}\n```",
    ],
)
def test_ambiguous_or_foreign_bodies_are_refused(body):
    with pytest.raises(ValueError):
        a.plan(body, 42, "owner", "cursor", NEW, False, True, NOW)


def test_history_block_is_invisible_to_the_checker():
    history = a.render_history([json.loads(a.BLOCK.findall(block())[0])])
    assert a.BLOCK.findall(history) == []

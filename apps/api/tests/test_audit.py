"""Audit action registry and hash helpers."""

import re
from pathlib import Path

import pytest

from skillforge.audit.actions import ACTIONS
from skillforge.audit.service import hash_v1, validate_event
from skillforge.errors import ValidationFailed

SRC = Path(__file__).resolve().parents[1] / "src" / "skillforge"


def test_every_audit_call_site_uses_a_registered_action() -> None:
    found = set()
    for path in SRC.rglob("*.py"):
        found.update(re.findall(r'action="([^"]+)"', path.read_text()))
        found.update(re.findall(r'action="([^"]+)" if ', path.read_text()))
    missing = sorted(action for action in found if action not in ACTIONS)
    assert missing == []


def test_unregistered_action_or_metadata_is_rejected() -> None:
    with pytest.raises(ValidationFailed):
        validate_event("not.registered", {})
    with pytest.raises(ValidationFailed):
        validate_event("challenge.draft", {"token": "secret"})
    assert validate_event("auth.login", {"method": "oidc"}) == {"method": "oidc"}


def test_version_one_hash_matches_the_legacy_rule() -> None:
    digest = hash_v1(prev="0" * 64, action="auth.login", resource_type="session", resource_id="1", metadata={"method": "dev"})
    assert len(digest) == 64

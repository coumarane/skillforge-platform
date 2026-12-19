from decimal import Decimal
from pathlib import Path

import pytest

from skillforge.errors import ValidationFailed
from skillforge.logic import (
    advisory_suggestion,
    confidential_relative_paths,
    score_exact,
    score_multi,
    score_trusted_result,
    transition_workspace,
    validate_package,
    validate_workspace_spec,
)

ROOT = Path(__file__).resolve().parents[3] / "challenges" / "examples" / "sql-null-handling"


def test_exact_and_proportional_scores() -> None:
    assert score_exact({"optionId": "a"}, {"correctOptionIds": ["a"]}, Decimal("1")) == Decimal("1")
    assert score_exact({"optionId": "b"}, {"correctOptionIds": ["a"]}, Decimal("1")) == Decimal("0")
    partial = score_multi(
        {"optionIds": ["a"]},
        {"correctOptionIds": ["a", "b"], "scoring": "proportional"},
        Decimal("1"),
    )
    assert partial == Decimal("0.50")
    penalized = score_multi(
        {"optionIds": ["a", "c"]},
        {"correctOptionIds": ["a", "b"], "scoring": "proportional", "penalizeExtra": True},
        Decimal("1"),
    )
    assert penalized == Decimal("0.00")


def test_candidate_claimed_score_is_ignored() -> None:
    assert score_trusted_result({"source": "candidate", "passed": 10, "total": 10}, Decimal("1")) == Decimal("0")
    assert score_trusted_result({"source": "trusted", "passed": 1, "total": 2}, Decimal("1")) == Decimal("0.50")
    assert score_exact({"optionId": "b", "score": 1}, {"correctOptionIds": ["a"]}, Decimal("1")) == Decimal("0")
    assert score_multi({"optionIds": ["a"], "score": 1}, {"correctOptionIds": ["a", "b"], "scoring": "all_or_nothing"}, Decimal("1")) == Decimal("0")


def test_advisory_copy_is_not_an_official_score() -> None:
    suggestion = advisory_suggestion({"text": "x" * 50})
    assert suggestion["model"] == "skillforge-advisory-stub"
    assert "official" not in suggestion


def test_workspace_spec_rejects_escape_paths() -> None:
    with pytest.raises(ValidationFailed):
        validate_workspace_spec({"privileged": True})
    with pytest.raises(ValidationFailed):
        validate_workspace_spec({"mounts": ["/var/run/docker.sock"]})
    with pytest.raises(ValidationFailed):
        validate_workspace_spec({"egress": ["169.254.169.254"]})
    with pytest.raises(ValidationFailed):
        validate_workspace_spec({"runAsRoot": True})
    validate_workspace_spec({"egress": ["docs.python.org"], "runAsRoot": False, "privileged": False})


def test_workspace_transition_guard() -> None:
    assert transition_workspace("requested", "provisioning") == "provisioning"
    with pytest.raises(ValidationFailed):
        transition_workspace("requested", "running")


def test_package_hides_confidential_paths() -> None:
    document = validate_package(ROOT)
    assert document["apiVersion"] == "skillforge.io/v1"
    assert confidential_relative_paths(ROOT) == ["solutions/answer.md"]

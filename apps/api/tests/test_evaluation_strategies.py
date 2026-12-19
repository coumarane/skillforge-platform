"""Strategy registry, projections of evidence, and the absence of strategy branches."""

from decimal import Decimal
from pathlib import Path

import pytest

from skillforge.errors import ValidationFailed
from skillforge.evaluation.strategies import get, register, registered, unregister
from skillforge.evaluation.strategies.registry import Result
from skillforge.logic import score_exact
from skillforge.services import evaluate_attempt

SERVICES = Path(__file__).resolve().parents[1] / "src" / "skillforge" / "services.py"
SENTINEL = "SENTINEL-ANSWER-KEY"


def test_unknown_strategy_is_rejected() -> None:
    with pytest.raises(ValidationFailed) as raised:
        get("not_a_strategy")
    assert raised.value.errors == [{"field": "/strategy", "code": "unknown_strategy", "message": "unknown scoring strategy"}]


def test_registered_strategy_evidence_omits_the_answer_key() -> None:
    for key, strategy in registered().items():
        if key == "manual_rubric":
            continue
        configuration = {
            "correctOptionIds": [SENTINEL],
            "scoring": "all_or_nothing",
            "notes": SENTINEL,
        }
        result = strategy.evaluate({"optionId": "a", "text": "short"}, configuration, Decimal("1"))
        encoded = str(result.evidence)
        assert SENTINEL not in encoded, key
        assert "correctOptionIds" not in result.evidence


def test_exact_match_scores_match_the_previous_function() -> None:
    configuration = {"correctOptionIds": ["a"], "scoring": "all_or_nothing"}
    strategy = get("exact_match")
    assert strategy.evaluate({"optionId": "a"}, configuration, Decimal("1")).score == score_exact({"optionId": "a"}, configuration, Decimal("1"))
    assert strategy.evaluate({"optionId": "b"}, configuration, Decimal("1")).score == Decimal("0")
    assert strategy.evaluate({"optionId": "b", "score": 1}, configuration, Decimal("1")).score == Decimal("0")


def test_multi_match_modes_follow_the_criterion_config() -> None:
    strategy = get("multi_match")
    all_or_nothing = {"correctOptionIds": ["a", "b"], "scoring": "all_or_nothing"}
    proportional = {"correctOptionIds": ["a", "b"], "scoring": "proportional"}
    assert strategy.evaluate({"optionIds": ["a", "b"]}, all_or_nothing, Decimal("1")).score == Decimal("1")
    assert strategy.evaluate({"optionIds": ["a"]}, all_or_nothing, Decimal("1")).score == Decimal("0")
    assert strategy.evaluate({"optionIds": ["a"], "score": 1}, proportional, Decimal("1")).score == Decimal("0.50")


def test_evaluate_attempt_source_has_no_strategy_branch() -> None:
    source = SERVICES.read_text()
    start = source.index("def evaluate_attempt")
    end = source.index("def recompute_scores")
    body = source[start:end]
    assert "strategy_key ==" not in body
    assert "strategy_key in" not in body
    assert evaluate_attempt.__name__ == "evaluate_attempt"


def test_a_fixture_strategy_registers_without_editing_evaluate_attempt() -> None:
    class FixtureStrategy:
        key = "fixture_timeout"
        version = "1"
        official = True
        timeout_seconds = 0.05

        def parse_config(self, payload: dict) -> object:
            return payload

        def evaluate(self, submission: dict, configuration: dict, maximum: Decimal) -> Result:
            return Result(score=maximum, evidence={"fixture": True})

    register(FixtureStrategy())
    try:
        assert get("fixture_timeout").timeout_seconds == 0.05
        source = SERVICES.read_text()
        assert "fixture_timeout" not in source
    finally:
        unregister("fixture_timeout")

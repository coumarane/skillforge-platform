"""Phase 1 scoring strategies and the trusted-result wrappers kept for later practical types."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ValidationError

from skillforge.errors import ValidationFailed
from skillforge.evaluation.strategies.registry import (
    AdvisoryConfig,
    AdvisoryEvidence,
    ExactMatchConfig,
    ExactMatchEvidence,
    ManualRubricConfig,
    MultiMatchConfig,
    MultiMatchEvidence,
    Result,
    TrustedResultConfig,
    TrustedResultEvidence,
    register,
)
from skillforge.logic import advisory_suggestion, score_exact, score_multi, score_trusted_result


def _parse(model: type[BaseModel], payload: dict[str, Any]) -> BaseModel:
    try:
        return model.model_validate(payload)
    except ValidationError as exc:
        raise ValidationFailed(
            "criterion configuration is invalid",
            errors=[{"field": "/configuration", "code": "invalid_configuration", "message": "criterion configuration is invalid"}],
        ) from exc


class _ExactMatch:
    key = "exact_match"
    version = "1"
    official = True
    timeout_seconds = 2.0

    def parse_config(self, payload: dict[str, Any]) -> BaseModel:
        return _parse(ExactMatchConfig, payload)

    def evaluate(self, submission: dict[str, Any], configuration: dict[str, Any], maximum: Decimal) -> Result:
        parsed = self.parse_config(configuration)
        data = parsed.model_dump(mode="json", by_alias=True)
        score = score_exact(submission, data, maximum)
        evidence = ExactMatchEvidence(matched=score == maximum)
        return Result(score=score, evidence=evidence.model_dump())


class _MultiMatch:
    key = "multi_match"
    version = "1"
    official = True
    timeout_seconds = 2.0

    def parse_config(self, payload: dict[str, Any]) -> BaseModel:
        return _parse(MultiMatchConfig, payload)

    def evaluate(self, submission: dict[str, Any], configuration: dict[str, Any], maximum: Decimal) -> Result:
        parsed = self.parse_config(configuration)
        data = parsed.model_dump(mode="json", by_alias=True)
        score = score_multi(submission, data, maximum)
        evidence = MultiMatchEvidence(scoring=str(data.get("scoring") or "all_or_nothing"))
        return Result(score=score, evidence=evidence.model_dump())


class _ManualRubric:
    key = "manual_rubric"
    version = "1"
    official = True
    timeout_seconds = 2.0

    def parse_config(self, payload: dict[str, Any]) -> BaseModel:
        return _parse(ManualRubricConfig, payload)

    def evaluate(self, submission: dict[str, Any], configuration: dict[str, Any], maximum: Decimal) -> Result:
        raise RuntimeError("manual rubric criteria are completed by a review row")


class _Advisory:
    key = "ai_advisory"
    version = "1"
    official = False
    timeout_seconds = 5.0

    def parse_config(self, payload: dict[str, Any]) -> BaseModel:
        return _parse(AdvisoryConfig, payload)

    def evaluate(self, submission: dict[str, Any], configuration: dict[str, Any], maximum: Decimal) -> Result:
        raw = advisory_suggestion(submission)
        evidence = AdvisoryEvidence.model_validate(raw)
        return Result(score=None, evidence=evidence.model_dump(by_alias=True))


class _TrustedResult:
    version = "1"
    official = True
    timeout_seconds = 5.0

    def __init__(self, key: str) -> None:
        self.key = key

    def parse_config(self, payload: dict[str, Any]) -> BaseModel:
        return _parse(TrustedResultConfig, payload)

    def evaluate(self, submission: dict[str, Any], configuration: dict[str, Any], maximum: Decimal) -> Result:
        score = score_trusted_result(submission.get("trustedResult") or {"source": "candidate"}, maximum)
        evidence = TrustedResultEvidence(source="trusted-runner")
        return Result(score=score, evidence=evidence.model_dump())


def register_phase1() -> None:
    register(_ExactMatch())
    register(_MultiMatch())
    register(_ManualRubric())
    register(_Advisory())
    for key in ("unit_test", "script", "kubernetes_api", "terraform_plan", "conftest"):
        register(_TrustedResult(key))

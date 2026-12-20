"""Scoring strategy registry. Unknown keys are validation failures, never a fallthrough."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Protocol

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from skillforge.errors import ValidationFailed


class StrategyConfig(BaseModel):
    model_config = ConfigDict(
        extra="ignore",
        str_strip_whitespace=True,
        alias_generator=to_camel,
        populate_by_name=True,
    )


class ExactMatchConfig(StrategyConfig):
    correct_option_ids: list[str] = Field(default_factory=list, max_length=50)
    scoring: str = Field(default="all_or_nothing", max_length=64)


class MultiMatchConfig(StrategyConfig):
    correct_option_ids: list[str] = Field(default_factory=list, max_length=50)
    scoring: str = Field(default="all_or_nothing", max_length=64)
    penalize_extra: bool = False


class ManualRubricConfig(StrategyConfig):
    notes: str = ""
    author_notes: str = ""


class AdvisoryConfig(StrategyConfig):
    pass


class TrustedResultConfig(StrategyConfig):
    pass


class ExactMatchEvidence(BaseModel):
    matched: bool


class MultiMatchEvidence(BaseModel):
    scoring: str


class AdvisoryEvidence(BaseModel):
    suggested_score: int = Field(alias="suggestedScore")
    narrative: str
    model: str
    prompt_template: str = Field(alias="promptTemplate")

    model_config = ConfigDict(populate_by_name=True)


class TrustedResultEvidence(BaseModel):
    source: str


@dataclass(frozen=True)
class Result:
    score: Decimal | None
    evidence: dict[str, Any]


class Strategy(Protocol):
    key: str
    version: str
    official: bool
    timeout_seconds: float

    def parse_config(self, payload: dict[str, Any]) -> BaseModel: ...

    def evaluate(self, submission: dict[str, Any], configuration: dict[str, Any], maximum: Decimal) -> Result: ...


_REGISTRY: dict[str, Strategy] = {}


def register(strategy: Strategy) -> None:
    _REGISTRY[strategy.key] = strategy


def unregister(strategy_key: str) -> None:
    _REGISTRY.pop(strategy_key, None)


def registered() -> dict[str, Strategy]:
    return dict(_REGISTRY)


def get(strategy_key: str) -> Strategy:
    found = _REGISTRY.get(strategy_key)
    if found is None:
        raise ValidationFailed(
            "unknown scoring strategy",
            errors=[{"field": "/strategy", "code": "unknown_strategy", "message": "unknown scoring strategy"}],
        )
    return found

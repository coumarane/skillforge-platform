"""Challenge type registry. Unknown keys are validation failures, never a fallthrough."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from skillforge.errors import ValidationFailed


class ConfigModel(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, alias_generator=to_camel, populate_by_name=True)


class ChallengeOption(ConfigModel):
    id: str = Field(min_length=1, max_length=64)
    markdown: str = Field(min_length=1, max_length=4000)


class ChoiceConfig(ConfigModel):
    options: list[ChallengeOption] = Field(default_factory=list, max_length=50)
    correct_option_ids: list[str] = Field(default_factory=list, max_length=50)
    scoring: Literal["all_or_nothing", "proportional"] = "all_or_nothing"
    penalize_extra: bool = False


class TrueFalseConfig(ConfigModel):
    correct_boolean: bool | None = None
    scoring: Literal["all_or_nothing"] = "all_or_nothing"


class TextConfig(ConfigModel):
    scoring: str = Field(default="manual", max_length=64)


class PublicOptions(ConfigModel):
    options: list[ChallengeOption] = Field(default_factory=list)


class PublicEmpty(ConfigModel):
    pass


@dataclass(frozen=True)
class CriterionDraft:
    strategy_key: str
    max_score: Decimal
    configuration: dict[str, Any]


class ChallengeType(Protocol):
    key: str
    version: str
    allowed_strategies: frozenset[str]
    needs_workspace: bool

    def parse_config(self, payload: dict[str, Any]) -> BaseModel: ...

    def public_projection(self, configuration: dict[str, Any]) -> dict[str, Any]: ...

    def default_criteria(self, configuration: dict[str, Any], rubric_max: Decimal) -> list[CriterionDraft]: ...

    def authoring_payload(
        self,
        *,
        options: list[dict[str, str]],
        correct_option_ids: list[str],
        scoring: str,
        penalize_extra: bool = False,
    ) -> dict[str, Any]: ...


_REGISTRY: dict[str, ChallengeType] = {}


def register(challenge_type: ChallengeType) -> None:
    _REGISTRY[challenge_type.key] = challenge_type


def unregister(type_key: str) -> None:
    _REGISTRY.pop(type_key, None)


def registered() -> dict[str, ChallengeType]:
    return dict(_REGISTRY)


def get(type_key: str) -> ChallengeType:
    found = _REGISTRY.get(type_key)
    if found is None:
        raise ValidationFailed(
            "unknown challenge type",
            errors=[{"field": "/type", "code": "unknown_type", "message": "unknown challenge type"}],
        )
    return found


def public_projection(type_key: str, configuration: dict[str, Any]) -> dict[str, Any]:
    return get(type_key).public_projection(configuration)

"""Phase 1 knowledge challenge types."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ValidationError

from skillforge.challenges.types.registry import (
    ChoiceConfig,
    CriterionDraft,
    PublicEmpty,
    PublicOptions,
    TextConfig,
    TrueFalseConfig,
    register,
)
from skillforge.errors import ValidationFailed


def _parse(model: type[BaseModel], payload: dict[str, Any]) -> BaseModel:
    try:
        return model.model_validate(payload)
    except ValidationError as exc:
        raise ValidationFailed(
            "challenge configuration is invalid",
            errors=[{"field": "/configuration", "code": "invalid_configuration", "message": "challenge configuration is invalid"}],
        ) from exc


class _ChoiceType:
    version = "1"
    needs_workspace = False

    def __init__(self, key: str, strategy: str) -> None:
        self.key = key
        self.allowed_strategies = frozenset({strategy})
        self._strategy = strategy

    def parse_config(self, payload: dict[str, Any]) -> BaseModel:
        parsed = _parse(ChoiceConfig, payload)
        data = parsed.model_dump(mode="json", by_alias=True)
        if self.key != "multiple_choice" and (data.get("scoring") != "all_or_nothing" or data.get("penalizeExtra")):
            raise ValidationFailed(
                "challenge configuration is invalid",
                errors=[{"field": "/scoring", "code": "invalid_scoring", "message": "challenge configuration is invalid"}],
            )
        if self.key == "multiple_choice" and data.get("penalizeExtra") and data.get("scoring") != "proportional":
            raise ValidationFailed(
                "challenge configuration is invalid",
                errors=[{"field": "/penalizeExtra", "code": "invalid_scoring", "message": "challenge configuration is invalid"}],
            )
        return parsed

    def public_projection(self, configuration: dict[str, Any]) -> dict[str, Any]:
        parsed = PublicOptions.model_validate({"options": configuration.get("options") or []})
        return parsed.model_dump(mode="json", by_alias=True)

    def default_criteria(self, configuration: dict[str, Any], rubric_max: Decimal) -> list[CriterionDraft]:
        parsed = self.parse_config(configuration)
        data = parsed.model_dump(mode="json", by_alias=True)
        criterion: dict[str, Any] = {
            "correctOptionIds": data.get("correctOptionIds") or [],
            "scoring": data.get("scoring"),
        }
        if self.key == "multiple_choice":
            criterion["penalizeExtra"] = bool(data.get("penalizeExtra"))
        return [CriterionDraft(strategy_key=self._strategy, max_score=Decimal("1"), configuration=criterion)]

    def authoring_payload(
        self,
        *,
        options: list[dict[str, str]],
        correct_option_ids: list[str],
        scoring: str,
        penalize_extra: bool = False,
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {"options": options, "correctOptionIds": correct_option_ids, "scoring": scoring}
        if self.key == "multiple_choice":
            payload["penalizeExtra"] = penalize_extra
        return payload


class _TrueFalseType:
    key = "true_false"
    version = "1"
    allowed_strategies = frozenset({"exact_match"})
    needs_workspace = False

    def parse_config(self, payload: dict[str, Any]) -> BaseModel:
        return _parse(TrueFalseConfig, payload)

    def public_projection(self, configuration: dict[str, Any]) -> dict[str, Any]:
        return PublicEmpty().model_dump()

    def default_criteria(self, configuration: dict[str, Any], rubric_max: Decimal) -> list[CriterionDraft]:
        parsed = self.parse_config(configuration)
        data = parsed.model_dump(mode="json", by_alias=True)
        correct = data.get("correctBoolean")
        ids = ["true"] if correct is True else ["false"] if correct is False else []
        return [CriterionDraft("exact_match", Decimal("1"), {"correctOptionIds": ids, "scoring": data.get("scoring")})]

    def authoring_payload(
        self,
        *,
        options: list[dict[str, str]],
        correct_option_ids: list[str],
        scoring: str,
        penalize_extra: bool = False,
    ) -> dict[str, Any]:
        correct = None
        if correct_option_ids == ["true"]:
            correct = True
        elif correct_option_ids == ["false"]:
            correct = False
        return {"correctBoolean": correct, "scoring": scoring}


class _TextType:
    version = "1"
    allowed_strategies = frozenset({"manual_rubric"})
    needs_workspace = False

    def __init__(self, key: str) -> None:
        self.key = key

    def parse_config(self, payload: dict[str, Any]) -> BaseModel:
        return _parse(TextConfig, payload)

    def public_projection(self, configuration: dict[str, Any]) -> dict[str, Any]:
        return PublicEmpty().model_dump()

    def default_criteria(self, configuration: dict[str, Any], rubric_max: Decimal) -> list[CriterionDraft]:
        self.parse_config(configuration)
        return [CriterionDraft("manual_rubric", rubric_max, {})]

    def authoring_payload(
        self,
        *,
        options: list[dict[str, str]],
        correct_option_ids: list[str],
        scoring: str,
        penalize_extra: bool = False,
    ) -> dict[str, Any]:
        return {"scoring": scoring}


def register_phase1() -> None:
    register(_ChoiceType("single_choice", "exact_match"))
    register(_ChoiceType("multiple_choice", "multi_match"))
    register(_TrueFalseType())
    register(_TextType("free_text"))
    register(_TextType("scenario"))

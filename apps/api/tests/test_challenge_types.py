"""Challenge type registry, projections, and the absence of type branches."""

from decimal import Decimal
from pathlib import Path

import pytest

from skillforge.challenges.types import get, public_projection, register, registered, unregister
from skillforge.challenges.types.registry import CriterionDraft, PublicEmpty
from skillforge.errors import ValidationFailed
from skillforge.services import create_challenge

SERVICES = Path(__file__).resolve().parents[1] / "src" / "skillforge" / "services.py"
SENTINEL = "SENTINEL-ANSWER-KEY"


def test_unknown_type_is_rejected() -> None:
    with pytest.raises(ValidationFailed) as raised:
        get("not_a_type")
    assert raised.value.errors == [{"field": "/type", "code": "unknown_type", "message": "unknown challenge type"}]


def test_public_projection_never_includes_answer_keys() -> None:
    for key, challenge_type in registered().items():
        configuration = {
            "options": [{"id": "a", "markdown": "A"}],
            "correctOptionIds": [SENTINEL],
            "correctBoolean": True,
            "answerKey": SENTINEL,
            "hiddenTests": SENTINEL,
            "scoring": "all_or_nothing",
        }
        projected = challenge_type.public_projection(configuration)
        encoded = str(projected)
        assert SENTINEL not in encoded, key
        assert "correctOptionIds" not in projected
        assert "correctBoolean" not in projected


def test_create_challenge_source_has_no_type_branch() -> None:
    source = SERVICES.read_text()
    start = source.index("def create_challenge")
    end = source.index("def publish_version")
    body = source[start:end]
    assert "type_key ==" not in body
    assert "type_key in" not in body


def test_a_fixture_type_registers_without_editing_create_challenge() -> None:
    class FixtureType:
        key = "fixture_note"
        version = "1"
        allowed_strategies = frozenset({"manual_rubric"})
        needs_workspace = False

        def parse_config(self, payload: dict) -> PublicEmpty:
            return PublicEmpty()

        def public_projection(self, configuration: dict) -> dict:
            return {}

        def default_criteria(self, configuration: dict, rubric_max: Decimal) -> list[CriterionDraft]:
            return [CriterionDraft("manual_rubric", rubric_max, {"fixture": True})]

        def authoring_payload(self, *, options: list, correct_option_ids: list[str], scoring: str, penalize_extra: bool = False) -> dict:
            return {}

    register(FixtureType())
    try:
        assert get("fixture_note").default_criteria({}, Decimal("2"))[0].configuration == {"fixture": True}
        assert public_projection("fixture_note", {"answerKey": SENTINEL}) == {}
        assert create_challenge.__name__ == "create_challenge"
        source = SERVICES.read_text()
        assert "fixture_note" not in source
    finally:
        unregister("fixture_note")

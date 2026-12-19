import pytest

from skillforge.challenges.markup import reject_html
from skillforge.errors import ValidationFailed


def test_raw_html_is_rejected() -> None:
    with pytest.raises(ValidationFailed, match="raw HTML"):
        reject_html("Choose <b>one</b>.", field="/instructionsMarkdown")
    assert reject_html("Choose **one**.", field="/instructionsMarkdown") == "Choose **one**."

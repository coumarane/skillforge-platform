"""Staff role validation without a database."""

import pytest

from skillforge.errors import ValidationFailed
from skillforge.organizations.members import validate_roles


def test_staff_roles_reject_candidate_and_platform_administrator() -> None:
    assert validate_roles(["recruiter", "interviewer"]) == ["recruiter", "interviewer"]
    with pytest.raises(ValidationFailed):
        validate_roles(["candidate"])
    with pytest.raises(ValidationFailed):
        validate_roles(["platform_administrator"])
    with pytest.raises(ValidationFailed):
        validate_roles(["recruiter", "challenges.solutions.read"])

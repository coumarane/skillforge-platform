"""Startup refuses settings that would weaken platform administrator MFA."""

import pytest

from skillforge.config import Settings


def _settings(monkeypatch: pytest.MonkeyPatch, amr: str) -> Settings:
    monkeypatch.setenv("PLATFORM_ADMIN_MFA_AMR", amr)
    return Settings(_env_file=None)


def test_the_default_second_factors_are_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PLATFORM_ADMIN_MFA_AMR", raising=False)
    assert Settings(_env_file=None).platform_admin_mfa_amr == "otp,hwk,swk,mfa"
    assert _settings(monkeypatch, " otp , hwk ").platform_admin_mfa_amr == " otp , hwk "


@pytest.mark.parametrize("amr", ["pwd", "otp,pwd", "kba", "pin,hwk"])
def test_a_single_factor_method_is_refused(monkeypatch: pytest.MonkeyPatch, amr: str) -> None:
    with pytest.raises(RuntimeError, match="single-factor"):
        _settings(monkeypatch, amr)


@pytest.mark.parametrize("amr", ["", " , "])
def test_an_empty_list_is_refused(monkeypatch: pytest.MonkeyPatch, amr: str) -> None:
    with pytest.raises(RuntimeError, match="at least one"):
        _settings(monkeypatch, amr)

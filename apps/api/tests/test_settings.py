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


def test_production_requires_an_erasure_ledger(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SKILLFORGE_ENV", "production")
    monkeypatch.setenv("SKILLFORGE_SESSION_SECRET", "x" * 32)
    monkeypatch.delenv("SKILLFORGE_ERASURE_LEDGER_URL", raising=False)
    with pytest.raises(RuntimeError, match="SKILLFORGE_ERASURE_LEDGER_URL"):
        Settings(_env_file=None)
    monkeypatch.setenv("SKILLFORGE_ERASURE_LEDGER_URL", "postgresql+psycopg://ledger@ledger.internal/skillforge_erasure_ledger")
    assert Settings(_env_file=None).erasure_ledger_url


@pytest.mark.parametrize(
    "ledger",
    [
        "postgresql+psycopg://other@db.internal:5432/skillforge",
        "postgresql+psycopg://ledger:secret@db.internal/skillforge",
    ],
)
def test_the_ledger_cannot_live_in_the_application_database(monkeypatch: pytest.MonkeyPatch, ledger: str) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://skillforge_app@db.internal:5432/skillforge")
    monkeypatch.setenv("SKILLFORGE_ERASURE_LEDGER_URL", ledger)
    with pytest.raises(RuntimeError, match="other than the application database"):
        Settings(_env_file=None)


def test_a_ledger_database_on_the_same_server_is_accepted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://skillforge_app@db.internal:5432/skillforge")
    monkeypatch.setenv("SKILLFORGE_ERASURE_LEDGER_URL", "postgresql+psycopg://ledger@db.internal:5432/skillforge_erasure_ledger")
    assert Settings(_env_file=None).erasure_ledger_url.endswith("/skillforge_erasure_ledger")

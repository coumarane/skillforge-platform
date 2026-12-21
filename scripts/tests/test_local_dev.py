"""Fixed-port local development (issue #261)."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/dev"))
spec = importlib.util.spec_from_file_location("local", ROOT / "scripts/dev/local.py")
local = importlib.util.module_from_spec(spec)
spec.loader.exec_module(local)

ADMIN = {"email": "owner@example.test", "name": "Owner Person", "first": "Owner", "last": "Person"}


def test_secrets_are_generated_once_and_kept(tmp_path):
    path = tmp_path / "secrets.json"
    first = local.load_secrets(path)
    assert set(first) == {"client_secret", "otp_secret", "session_secret", "app_db_password"}
    assert local.load_secrets(path) == first
    assert path.stat().st_mode & 0o777 == 0o600


def test_account_ids_are_stable_and_case_insensitive():
    assert local.account_id("Owner@Example.test") == local.account_id("owner@example.test")
    assert local.account_id("a@example.test") != local.account_id("b@example.test")


def test_realm_uses_fixed_ids_the_file_password_and_the_localhost_callback(tmp_path):
    stored = local.load_secrets(tmp_path / "secrets.json")
    realm = local.build_realm(stored, {"password": "Fixed123&", "administrator": ADMIN})
    users = {user["email"]: user for user in realm["users"]}
    assert "owner@example.test" in users and "admin@acme.test" in users
    assert all(user["id"] == local.account_id(email) for email, user in users.items())
    assert all(user["credentials"][0]["value"] == "Fixed123&" for user in users.values())
    client = realm["clients"][0]
    assert client["secret"] == stored["client_secret"]
    assert "http://localhost:3000/api/v1/auth/callback" in client["redirectUris"]
    assert "http://localhost:3000/" in client["attributes"]["post.logout.redirect.uris"].split("##")
    # Same inputs, same realm: a restart does not force Keycloak to be recreated.
    assert local.build_realm(stored, {"password": "Fixed123&", "administrator": ADMIN}) == realm


def test_default_password_without_a_file(tmp_path):
    realm = local.build_realm(local.load_secrets(tmp_path / "secrets.json"), {})
    assert {user["credentials"][0]["value"] for user in realm["users"]} == {local.DEFAULT_PASSWORD}


def test_api_env_uses_fixed_ports_and_keeps_execution_and_dev_login_off(tmp_path):
    stored = local.load_secrets(tmp_path / "secrets.json")
    text, values = local.api_env(stored)
    assert text.startswith(local.MARKER)
    assert values["OIDC_ISSUER_URL"] == "http://localhost:8080/realms/skillforge"
    assert values["OIDC_REDIRECT_URI"] == "http://localhost:3000/api/v1/auth/callback"
    assert values["OIDC_CLIENT_SECRET"] == stored["client_secret"]
    assert ":5433/skillforge" in values["DATABASE_URL"] and values["DATABASE_URL"].startswith("postgresql+psycopg://skillforge_app:")
    assert values["SKILLFORGE_ERASURE_LEDGER_URL"].endswith("/skillforge_erasure_ledger")
    assert values["SKILLFORGE_EXECUTION_ENABLED"] == "false" and values["SKILLFORGE_DEV_LOGIN"] == "false"
    assert values["SKILLFORGE_ENV"] == "local"
    for line in text.splitlines()[1:]:
        key, _, _ = line.partition("=")
        assert key in values


def test_refuses_to_replace_an_env_file_it_did_not_write(tmp_path, monkeypatch):
    foreign = tmp_path / ".env"
    foreign.write_text("DATABASE_URL=postgresql://someone-else\n")
    monkeypatch.setattr(local, "API_ENV", foreign)
    with pytest.raises(SystemExit, match="not written by local.py"):
        local.write_files()
    assert foreign.read_text() == "DATABASE_URL=postgresql://someone-else\n"


def test_write_files_reports_realm_changes(tmp_path, monkeypatch):
    monkeypatch.setattr(local, "API_ENV", tmp_path / ".env")
    monkeypatch.setattr(local, "DEV", tmp_path / "dev")
    monkeypatch.setattr(local, "REALM_FILE", tmp_path / "dev" / "realm.json")
    monkeypatch.setattr(local, "SECRETS", tmp_path / "dev" / "secrets.json")
    monkeypatch.setattr(local.environment, "local_accounts", lambda: {"password": "Fixed123&"})
    assert local.write_files()[-1] is True
    assert local.write_files()[-1] is False
    monkeypatch.setattr(local.environment, "local_accounts", lambda: {"password": "Other123&"})
    assert local.write_files()[-1] is True
    assert json.loads((tmp_path / "dev" / "realm.json").read_text())["users"][0]["credentials"][0]["value"] == "Other123&"
    assert (tmp_path / ".env").stat().st_mode & 0o777 == 0o600

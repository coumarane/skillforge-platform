"""Per-user local accounts for development stacks (issue #259)."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/dev"))
spec = importlib.util.spec_from_file_location("environment", ROOT / "scripts/dev/environment.py")
env = importlib.util.module_from_spec(spec)
spec.loader.exec_module(env)

ADMIN = {"email": "Owner@Example.test", "name": "Owner Person"}


def write(path, data):
    path.write_text(json.dumps(data))
    return path


def test_no_file_means_no_local_accounts(tmp_path):
    assert env.local_accounts(tmp_path / "missing.json") == {}


def test_reads_password_and_administrator(tmp_path):
    accounts = env.local_accounts(write(tmp_path / "a.json", {"password": "Fixed123&", "administrator": ADMIN}))
    assert accounts["password"] == "Fixed123&"
    assert accounts["administrator"] == {"email": "owner@example.test", "name": "Owner Person", "first": "Owner", "last": "Person"}


def test_environment_variable_names_the_file(tmp_path, monkeypatch):
    monkeypatch.setenv("SKILLFORGE_DEV_ACCOUNTS", str(write(tmp_path / "a.json", {"password": "Fixed123&"})))
    assert env.local_accounts() == {"password": "Fixed123&"}


def test_refuses_a_file_inside_the_repository():
    inside = ROOT / ".local" / "dev-accounts-test.json"
    inside.parent.mkdir(exist_ok=True)
    write(inside, {"password": "Fixed123&"})
    try:
        with pytest.raises(SystemExit, match="inside the repository"):
            env.local_accounts(inside)
    finally:
        inside.unlink()


@pytest.mark.parametrize(
    "data",
    [
        {"password": "short"},
        {"password": 12345678},
        {"administrator": {"email": "not-an-address"}},
        {"administrator": {"email": "admin@acme.test"}},
        {"unknown": True},
        [],
    ],
)
def test_refuses_invalid_files(tmp_path, data):
    with pytest.raises(SystemExit):
        env.local_accounts(write(tmp_path / "a.json", data))


def test_realm_adds_the_administrator_with_the_shared_password():
    extra = {"email": "owner@example.test", "name": "Owner Person", "first": "Owner", "last": "Person"}
    realm = env.keycloak_realm("client", "Fixed123&", "otp", extra)
    users = {user["email"]: user for user in realm["users"]}
    assert set(users) == {email for email, _, _ in env.STAFF} | {"owner@example.test"}
    assert all(user["credentials"][0]["value"] == "Fixed123&" for user in users.values())
    assert [c["type"] for c in users["owner@example.test"]["credentials"]] == ["password"]
    assert users["owner@example.test"]["firstName"] == "Owner"


def test_realm_keeps_existing_account_ids():
    first = env.keycloak_realm("client", "Fixed123&", "otp")
    ids = {user["email"]: user["id"] for user in first["users"]}
    again = env.keycloak_realm("client", "Other123&", "otp", ids=ids)
    assert {user["email"]: user["id"] for user in again["users"]} == ids


def _stack(tmp_path, realm):
    compose = tmp_path / "compose.json"
    compose.write_text(json.dumps({"services": {}, "configs": {"realm": {"content": json.dumps(realm)}}}))
    return {"compose": str(compose)}, compose


def test_apply_updates_an_existing_realm_and_keeps_ids_and_secrets(tmp_path, monkeypatch):
    original = env.keycloak_realm("client-secret", "random-old", "otp-secret")
    state, compose = _stack(tmp_path, original)
    monkeypatch.setenv("SKILLFORGE_DEV_ACCOUNTS", str(write(tmp_path / "a.json", {"password": "Fixed123&", "administrator": ADMIN})))
    assert env.apply_local_accounts(state) is True
    config = json.loads(compose.read_text())
    realm = json.loads(config["configs"]["realm"]["content"])
    assert config[env.ADMINISTRATOR_KEY] == "owner@example.test"
    assert realm["clients"][0]["secret"] == "client-secret"
    before = {user["email"]: user["id"] for user in original["users"]}
    after = {user["email"]: user["id"] for user in realm["users"]}
    assert all(after[email] == before[email] for email in before)
    assert all(user["credentials"][0]["value"] == "Fixed123&" for user in realm["users"])
    otp = [c for user in realm["users"] for c in user["credentials"] if c["type"] == "otp"]
    assert json.loads(otp[0]["secretData"])["value"] == "otp-secret"
    # Applying the same file again changes nothing.
    assert env.apply_local_accounts(state) is False


def test_apply_without_a_file_leaves_the_realm_alone(tmp_path, monkeypatch):
    state, compose = _stack(tmp_path, env.keycloak_realm("client", "random", "otp"))
    before = compose.read_text()
    monkeypatch.setenv("SKILLFORGE_DEV_ACCOUNTS", str(tmp_path / "missing.json"))
    assert env.apply_local_accounts(state) is False
    assert compose.read_text() == before


def test_removing_the_administrator_from_the_file_removes_it_from_the_realm(tmp_path, monkeypatch):
    state, compose = _stack(tmp_path, env.keycloak_realm("client", "random", "otp"))
    accounts = write(tmp_path / "a.json", {"password": "Fixed123&", "administrator": ADMIN})
    monkeypatch.setenv("SKILLFORGE_DEV_ACCOUNTS", str(accounts))
    env.apply_local_accounts(state)
    write(accounts, {"password": "Fixed123&"})
    assert env.apply_local_accounts(state) is True
    config = json.loads(compose.read_text())
    assert env.ADMINISTRATOR_KEY not in config
    assert "owner@example.test" not in {user["email"] for user in json.loads(config["configs"]["realm"]["content"])["users"]}

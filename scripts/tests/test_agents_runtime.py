import importlib.util
import json
import shutil
import sys
import tempfile
import tomllib
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[2]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


skills = load("skills", "scripts/agents/check-skills.py")
env = load("environment", "scripts/dev/environment.py")


def test_client_examples():
    base = ROOT / "docs/agents/examples/mcp"
    claude = json.loads((base / "claude.mcp.json").read_text())["mcpServers"]
    cursor = json.loads((base / "cursor.mcp.json").read_text())["mcpServers"]
    codex = tomllib.loads((base / "codex-mcp.toml").read_text())["mcp_servers"]
    assert claude["github"]["type"] == "http"
    assert "${env:GITHUB_TOKEN}" in cursor["github"]["headers"]["Authorization"]
    assert codex["github"]["bearer_token_env_var"] == "GITHUB_TOKEN"
    for servers in [claude, cursor, codex]:
        assert servers["github"]["url"].endswith("/readonly")
        assert "@playwright/mcp@0.0.68" in servers["playwright"]["args"]
        assert "--allowed-origins" in servers["playwright"]["args"]
        assert "--sandbox" in servers["playwright"]["args"]
        assert "--no-sandbox" not in servers["playwright"]["args"]


def test_reference_only_wrappers(tmp_path):
    skill = tmp_path / ".agents/skills/test/SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("---\nname: test\ndescription: test\n---\nCANONICAL BODY\n")
    with patch.object(skills, "ROOT", tmp_path), patch.object(sys, "argv", ["check-skills", "--wrappers"]):
        skills.main()
    wrapper = tmp_path / ".claude/skills/test/SKILL.md"
    assert ".agents/skills/test/SKILL.md" in wrapper.read_text()
    assert "CANONICAL BODY" not in wrapper.read_text()
    with patch.object(skills, "ROOT", tmp_path), patch.object(sys, "argv", ["check-skills"]):
        skills.main()
    wrapper.write_text("UNRELATED")
    with patch.object(skills, "ROOT", tmp_path), patch.object(sys, "argv", ["check-skills", "--wrappers"]), pytest.raises(SystemExit):
        skills.main()


def test_runtime_ports_and_projects(tmp_path):
    states = []
    try:
        with patch.object(env, "command", return_value=""):
            for name in ["a", "b"]:
                states.append(env.start(tmp_path / name / "environment.json"))
        assert states[0]["project"] != states[1]["project"]
        for state in states:
            config = json.loads(Path(state["compose"]).read_text())
            services = config["services"]
            assert set(services) == {"postgres", "valkey", "minio", "mailpit", "keycloak"}
            assert sum(len(s["ports"]) for s in services.values()) == 7
            assert services["keycloak"]["image"] == "quay.io/keycloak/keycloak:26.8.3"
            assert oct(Path(state["compose"]).stat().st_mode & 0o777) == "0o600"
            realm = json.loads(config["configs"]["realm"]["content"])
            client = realm["clients"][0]
            assert client["attributes"]["pkce.code.challenge.method"] == "S256"
            assert not client["publicClient"] and not client["directAccessGrantsEnabled"] and not client["implicitFlowEnabled"]
            assert all(uri.startswith("http://127.0.0.1/") for uri in client["redirectUris"])
            assert not realm["registrationAllowed"] and realm["bruteForceProtected"]
            assert len(client["secret"]) >= 40
            for service in services.values():
                assert all(p["published"] == "0" and p["host_ip"] == "127.0.0.1" for p in service["ports"])
        with patch.object(env, "command", return_value=""), pytest.raises(FileExistsError):
            env.start(tmp_path / "a/environment.json")
    finally:
        for state in states:
            Path(state["temporary"]).rmdir()


def test_cleanup_removes_node_files_only_for_its_project(tmp_path):
    project = "skillforge-" + "a" * 32
    owned = Path(tempfile.mkdtemp(prefix=project + "-"))
    other = Path(tempfile.mkdtemp(prefix="skillforge-" + "b" * 32 + "-"))
    try:
        cache = owned / "node-compile-cache"
        cache.mkdir()
        (cache / "entry").write_text("node")
        (other / "keep").write_text("other")
        env.remove_temporary({"project": project, "temporary": str(owned)})
        assert not owned.exists()
        assert (other / "keep").read_text() == "other"
        env.remove_temporary({"project": project, "temporary": str(owned)})
        foreign = tmp_path / "not-this-project"
        foreign.mkdir()
        with pytest.raises(ValueError):
            env.remove_temporary({"project": project, "temporary": str(foreign)})
        assert foreign.is_dir()
        with pytest.raises(ValueError):
            env.remove_temporary({"project": project, "temporary": tempfile.gettempdir()})
        assert Path(tempfile.gettempdir()).is_dir()
    finally:
        if other.exists():
            shutil.rmtree(other)


def test_cleanup_is_project_scoped():
    state = {"project": "skillforge-test", "compose": "/safe/config"}
    with patch.object(env.subprocess, "check_output", return_value="") as called:
        env.stop(state, True)
    argv = called.call_args.args[0]
    assert argv == ["docker", "compose", "--project-name", "skillforge-test", "--file", "/safe/config", "down", "--volumes"]

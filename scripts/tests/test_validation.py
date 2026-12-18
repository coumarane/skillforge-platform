import importlib.util
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[2]


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts/ci" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


scanner = load("scan-secrets")
api = load("check-openapi")


@pytest.mark.parametrize(
    "value",
    [
        {},
        {"openapi": "3.1.0"},
        {"openapi": "3.1.0", "info": {"title": "test", "version": "1"}, "paths": []},
    ],
)
def test_invalid_openapi(value):
    with pytest.raises(Exception):
        api.validate_document(value)


def test_contract_required_and_drift(tmp_path):
    path = tmp_path / "api.json"
    with pytest.raises(ValueError):
        api.check(path, True)
    api.check(path)
    path.write_text('{"openapi":"3.1.0","info":{"title":"test","version":"1"},"paths":{}}')
    api.check(path, True)
    with pytest.raises(ValueError):
        api.check(path, True, {})


def test_remote_reference_rejected():
    with pytest.raises(ValueError):
        api.validate_document({"$ref": "https://example.test/untrusted"})


@pytest.fixture
def scan_repo(tmp_path):
    subprocess.run(["git", "init", str(tmp_path)], check=True, capture_output=True)
    return tmp_path


def test_scanner_execution_error(scan_repo, capsys):
    assert scanner.scan(scan_repo, Path("/nonexistent/gitleaks")) == 1
    with patch.object(
        scanner.subprocess,
        "run",
        side_effect=[
            subprocess.CompletedProcess([], 0, "8.24.2"),
            subprocess.CompletedProcess([], 2, b"private-secret", b"private-secret"),
        ],
    ):
        assert scanner.scan(scan_repo, Path("gitleaks"), mode="history") == 1
    assert "private-secret" not in capsys.readouterr().out


def test_real_clean_secret_redaction_concurrency(scan_repo, capsys):
    binary = ROOT / ".local/bin/gitleaks"
    assert binary.exists(), "install pinned tools before running scanner regression tests"
    assert scanner.scan(scan_repo, binary) == 0
    # Synthetic token assembled at runtime, never a working credential.
    value = "ghp_" + "aB3dE5fG7hI9jK1lM3nO5pQ7rS9tU1vW3xY5"
    (scan_repo / "synthetic.txt").write_text("token = " + value)
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert list(pool.map(lambda _: scanner.scan(scan_repo, binary), range(2))) == [
            1,
            1,
        ]
    output = capsys.readouterr().out
    assert value not in output and "Raw output suppressed" in output


def test_exact_prose_exception_does_not_allow_secrets_in_same_file(scan_repo):
    binary = ROOT / ".local/bin/gitleaks"
    target = scan_repo / "docs/operations/DEPLOYMENT_STRATEGY.md"
    target.parent.mkdir(parents=True)
    prose = (ROOT / "docs/operations/DEPLOYMENT_STRATEGY.md").read_text()
    target.write_text(prose + "\n")
    assert scanner.scan(scan_repo, binary) == 0
    target.write_text(prose + "\napi_key = " + "".join(["f8B7c6D5e4F3g2H1", "j9K8l7M6n5P4q3R2"]) + "\n")
    assert scanner.scan(scan_repo, binary) == 1

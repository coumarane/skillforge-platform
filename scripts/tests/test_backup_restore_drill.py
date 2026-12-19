import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def load():
    spec = importlib.util.spec_from_file_location("backup_restore_drill", ROOT / "scripts/ops/backup_restore_drill.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


drill = load()


def test_drill_refuses_ordinary_development_databases():
    with pytest.raises(ValueError):
        drill.refuse_ordinary_database("skillforge", "skillforge-" + "a" * 32)
    with pytest.raises(ValueError):
        drill.refuse_ordinary_database("skillforge_" + "a" * 32, "skillforge-test")


def test_drill_accepts_only_the_worktree_project_database():
    project = "skillforge-" + "b" * 32
    drill.refuse_ordinary_database(project.replace("-", "_"), project)


def test_load_state_refuses_another_worktree(tmp_path):
    path = tmp_path / "environment.json"
    path.write_text('{"root": "/other", "project": "skillforge-' + "c" * 32 + '", "compose": "/other/x.json"}')
    with pytest.raises(ValueError):
        drill.load_state(path)

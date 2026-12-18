#!/usr/bin/env python3
"""Fail-closed Gitleaks wrapper. Scanner output never reaches logs."""

import argparse
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VERSION = "8.24.2"


def scan(root, executable, mode="worktree", revision=None):
    try:
        version = subprocess.run([str(executable), "version"], capture_output=True, text=True, check=True).stdout.strip()
        if version != VERSION:
            raise ValueError("wrong version")
        common = [
            "--no-banner",
            "--redact=100",
            "--ignore-gitleaks-allow",
            "--gitleaks-ignore-path",
            os.devnull,
            "--config",
            str(ROOT / ".gitleaks.toml"),
        ]
        if mode == "worktree":
            with tempfile.TemporaryDirectory(prefix="skillforge-scan-") as directory:
                paths = subprocess.check_output(
                    [
                        "git",
                        "ls-files",
                        "-z",
                        "--cached",
                        "--others",
                        "--exclude-standard",
                    ],
                    cwd=root,
                ).split(b"\0")
                for name in set(paths) - {b""}:
                    relative = Path(os.fsdecode(name))
                    if relative.is_absolute() or ".." in relative.parts:
                        raise ValueError("unsafe path")
                    source = root / relative
                    if source.is_symlink() or not source.exists():
                        continue
                    dest = Path(directory) / relative
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source, dest)
                result = subprocess.run([str(executable), "dir", directory, *common], capture_output=True)
        else:
            if mode == "pr":
                if not revision or not re.fullmatch(r"[0-9a-f]{40}\.\.[0-9a-f]{40}", revision):
                    raise ValueError("PR range must contain two full commit SHAs")
                log_options = revision
            else:
                log_options = "--all"
            result = subprocess.run(
                [
                    str(executable),
                    "git",
                    str(root),
                    "--log-opts=" + log_options,
                    *common,
                ],
                capture_output=True,
            )
        if result.returncode:
            print("Secret scan failed: findings or scanner execution error. Raw output suppressed; investigate privately.")
            return 1
        print("Gitleaks scan passed: " + mode)
        return 0
    except (OSError, ValueError, subprocess.SubprocessError):
        print("Secret scan failed: scanner unavailable, wrong version, or execution error. Raw output suppressed.")
        return 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["worktree", "history", "pr"], default="worktree")
    parser.add_argument("--range", dest="revision")
    args = parser.parse_args()
    raise SystemExit(scan(ROOT, ROOT / ".local/bin/gitleaks", args.mode, args.revision))

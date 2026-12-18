#!/usr/bin/env python3
"""Audit the locked application dependency set without installing target packages."""

import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
with tempfile.TemporaryDirectory(prefix="skillforge-audit-") as directory:
    path = Path(directory) / "requirements.txt"
    subprocess.run(
        [
            "uv",
            "export",
            "--locked",
            "--no-dev",
            "--no-emit-project",
            "--format",
            "requirements-txt",
            "--output-file",
            str(path),
        ],
        cwd=ROOT / "apps/api",
        check=True,
        stdout=subprocess.DEVNULL,
    )
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip_audit",
            "--no-deps",
            "--disable-pip",
            "--require-hashes",
            "-r",
            str(path),
        ],
        check=True,
    )

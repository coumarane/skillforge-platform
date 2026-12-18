#!/usr/bin/env python3
"""Check relative Markdown links in the instruction set."""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LINK = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
ROOTS = [
    ROOT / "AGENTS.md",
    ROOT / "CLAUDE.md",
    ROOT / "GEMINI.md",
    ROOT / "CONTRIBUTING.md",
    ROOT / "README.md",
    ROOT / ".github/copilot-instructions.md",
    ROOT / "docs",
    ROOT / "specs",
    ROOT / ".agents",
    ROOT / ".cursor/rules",
]


def files() -> list[Path]:
    found: list[Path] = []
    for entry in ROOTS:
        if entry.is_file():
            found.append(entry)
        elif entry.is_dir():
            found.extend(entry.rglob("*.md"))
            found.extend(entry.rglob("*.mdc"))
    return found


def main() -> int:
    missing: list[str] = []
    for path in files():
        text = path.read_text(encoding="utf-8")
        # Examples and verbatim archived reviews may contain historical paths.
        text = re.sub(r"(?ms)^(`{3,}|~{3,}).*?^\1[ \t]*$", "", text)
        for match in LINK.finditer(text):
            target = match.group(1).strip()
            if target.startswith(("http://", "https://", "mailto:")):
                continue
            if target.startswith("#"):
                continue
            target = target.split("#", 1)[0].strip()
            if not target:
                continue
            resolved = (path.parent / target).resolve()
            if not resolved.exists():
                missing.append(f"{path.relative_to(ROOT)} -> {target}")
    if missing:
        print("\n".join(missing), file=sys.stderr)
        return 1
    print(f"checked {len(files())} files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

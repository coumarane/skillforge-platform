#!/usr/bin/env python3
"""Check canonical skill adapters; optionally create reference-only Windows wrappers."""

import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def wrapper(skill):
    metadata = skill.read_text().split("---", 2)[1].strip()
    name = skill.parent.name
    return (
        f"---\n{metadata}\n---\n\nRead and follow `.agents/skills/{name}/SKILL.md` "
        "from the repository root before acting.\n"
        "This generated adapter contains no procedure; the canonical file is authoritative.\n"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wrappers", action="store_true")
    args = parser.parse_args()
    skills = list((ROOT / ".agents/skills").glob("*/SKILL.md"))
    for skill in skills:
        adapter = ROOT / ".claude/skills" / skill.parent.name
        if args.wrappers:
            if adapter.is_symlink():
                if adapter.resolve() != skill.parent.resolve():
                    raise SystemExit("unexpected symlink; refusing replacement")
                adapter.unlink()
            adapter.mkdir(parents=True, exist_ok=True)
            target = adapter / "SKILL.md"
            if target.exists() and target.read_text() != wrapper(skill):
                raise SystemExit("existing non-generated content; refusing replacement")
            target.write_text(wrapper(skill))
        elif adapter.is_symlink():
            if adapter.resolve() != skill.parent.resolve():
                raise SystemExit("broken or redirected skill adapter")
        elif (adapter / "SKILL.md").is_file():
            if (adapter / "SKILL.md").read_text() != wrapper(skill):
                raise SystemExit("stale or divergent wrapper")
        else:
            raise SystemExit("skill adapter unavailable; see portability instructions")
    print(f"{len(skills)} canonical skill adapters verified")


if __name__ == "__main__":
    main()

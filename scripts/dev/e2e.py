#!/usr/bin/env python3
"""Run the Playwright invite-take-score-publish path against this worktree's isolated stack."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "dev"))

from environment import endpoints, identity, read_state  # noqa: E402


def main() -> int:
    state = read_state()
    ports = endpoints(state)
    details = identity(state)
    compose = json.loads(Path(state["compose"]).read_text())
    admin_password = compose["services"]["keycloak"]["environment"]["KC_BOOTSTRAP_ADMIN_PASSWORD"]
    web = os.environ.get("SKILLFORGE_E2E_WEB")
    if not web:
        raise SystemExit("Set SKILLFORGE_E2E_WEB to the isolated web origin printed by environment.py serve.")
    env = os.environ.copy()
    env.update(
        {
            "SKILLFORGE_E2E_WEB": web,
            "SKILLFORGE_E2E_MAILPIT": "http://" + ports["mailpit:8025"],
            "SKILLFORGE_E2E_KEYCLOAK": details["issuer"],
            "SKILLFORGE_E2E_KEYCLOAK_ADMIN_PASSWORD": admin_password,
            "SKILLFORGE_E2E_PASSWORD": details["password"],
        }
    )
    print(json.dumps({"web": web, "mailpit": env["SKILLFORGE_E2E_MAILPIT"]}, indent=2), flush=True)
    return subprocess.call(["npx", "playwright", "test"], cwd=ROOT / "apps" / "web", env=env)


if __name__ == "__main__":
    raise SystemExit(main())

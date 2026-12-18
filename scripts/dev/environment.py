#!/usr/bin/env python3
"""Per-worktree local services. Resources are identified by an unpredictable project id."""

import argparse
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / ".local/environment.json"
PORTS = {
    "postgres": [5432],
    "valkey": [6379],
    "minio": [9000, 9001],
    "mailpit": [1025, 8025],
}


def command(state, *args):
    return subprocess.check_output(
        [
            "docker",
            "compose",
            "--project-name",
            state["project"],
            "--file",
            state["compose"],
            *args,
        ],
        text=True,
    )


def read_state(path=STATE):
    state = json.loads(path.read_text())
    if state["root"] != str(ROOT) or not state["project"].startswith("skillforge-") or Path(state["compose"]).parent != path.parent:
        raise ValueError("environment does not belong to this worktree")
    return state


def start(path=STATE):
    path.parent.mkdir(parents=True, exist_ok=True)
    project = "skillforge-" + uuid.uuid4().hex
    temporary = tempfile.mkdtemp(prefix=project + "-")
    state = dict(
        project=project,
        root=str(ROOT),
        compose=str(path.parent / (project + ".json")),
        temporary=temporary,
    )
    # Exclusive creation prevents concurrent starts from taking over one worktree.
    try:
        with path.open("x") as out:
            json.dump(state, out)
    except BaseException:
        os.rmdir(temporary)
        raise
    password = secrets.token_hex(24)
    services = {
        "postgres": dict(
            image="postgres:17.6",
            environment={
                "POSTGRES_USER": "skillforge",
                "POSTGRES_PASSWORD": password,
                "POSTGRES_DB": project.replace("-", "_"),
            },
            volumes=["pg:/var/lib/postgresql/data"],
            healthcheck=dict(
                test=["CMD-SHELL", "pg_isready -U skillforge"],
                interval="2s",
                timeout="5s",
                retries=30,
            ),
        ),
        "valkey": dict(
            image="valkey/valkey:8.1.4",
            healthcheck=dict(
                test=["CMD", "valkey-cli", "ping"],
                interval="2s",
                timeout="5s",
                retries=30,
            ),
        ),
        "minio": dict(
            image=os.environ.get("SKILLFORGE_DEV_MINIO_IMAGE", "minio/minio:RELEASE.2025-09-07T16-13-09Z"),
            command=["server", "/data", "--console-address", ":9001"],
            environment={
                "MINIO_ROOT_USER": "skillforge",
                "MINIO_ROOT_PASSWORD": password,
            },
            volumes=["objects:/data"],
        ),
        "mailpit": dict(image="axllent/mailpit:v1.27.7"),
    }
    for name, service in services.items():
        service["ports"] = [dict(target=port, host_ip="127.0.0.1", published="0", protocol="tcp") for port in PORTS[name]]
        service["labels"] = {"skillforge.environment": project}
    config = dict(services=services, volumes={"pg": {}, "objects": {}})
    compose = Path(state["compose"])
    compose.write_text(json.dumps(config))
    compose.chmod(0o600)
    try:
        command(state, "up", "--detach", "--wait", "--wait-timeout", "90")
    except BaseException:
        # Ownership is retained for explicit retry/cleanup if Docker is unavailable.
        raise
    return state


def endpoints(state):
    return {f"{name}:{port}": command(state, "port", name, str(port)).strip() for name, ports in PORTS.items() for port in ports}


def stop(state, cleanup=False):
    # Exact random project plus its generated config: never global prune.
    command(state, "down", *(["--volumes"] if cleanup else []))
    if cleanup and re.fullmatch(r"skillforge-[0-9a-f]{32}", state["project"]):
        # Private web copy made by serve.py for this exact project only.
        shutil.rmtree(ROOT / ".local" / state["project"], ignore_errors=True)


def health(state):
    raw = command(state, "ps", "--format", "json")
    rows = json.loads(raw) if raw.lstrip().startswith("[") else [json.loads(line) for line in raw.splitlines()]
    if len(rows) != 4 or any(row["State"] != "running" or row.get("Health") not in ("", "healthy", None) for row in rows):
        raise ValueError("environment is not healthy")
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["start", "endpoints", "health", "stop", "cleanup", "serve"])
    args = parser.parse_args()
    if args.action == "start":
        if STATE.exists():
            state = read_state()
            command(state, "up", "--detach", "--wait", "--wait-timeout", "90")
        else:
            state = start()
    else:
        state = read_state()
    if args.action in ("start", "endpoints"):
        print(json.dumps(endpoints(state), indent=2))
    elif args.action == "health":
        health(state)
        print("services healthy")
    elif args.action in ("stop", "cleanup"):
        stop(state, args.action == "cleanup")
        if args.action == "cleanup":
            os.rmdir(state["temporary"])  # refuses to destroy unexpected temporary content
            Path(state["compose"]).unlink()
            STATE.unlink()
    elif args.action == "serve":
        from serve import serve

        serve(state, endpoints(state))


if __name__ == "__main__":
    main()

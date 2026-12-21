#!/usr/bin/env python3
"""Opt-in real Docker check; cleans up only the two projects it creates."""

import argparse
import json
import re
import signal
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

import environment as env
import oidc_check

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--servers", action="store_true")
args = parser.parse_args()
with tempfile.TemporaryDirectory(prefix="skillforge-runtime-check-", dir=env.ROOT / ".local") as directory:
    paths = [Path(directory) / name / "environment.json" for name in ["a", "b"]]
    processes = []
    logs = []
    try:
        states = [env.start(path) for path in paths]
        endpoints = [env.endpoints(state) for state in states]
        assert set(endpoints[0].values()).isdisjoint(endpoints[1].values())
        for state in states:
            env.health(state)
        servers = []
        if args.servers:
            for path in paths:
                log = path.parent / "servers.log"
                output = log.open("w")
                logs.append(output)
                process = subprocess.Popen(
                    [sys.executable, str(env.ROOT / "scripts/dev/serve.py"), str(path)], stdout=output, stderr=subprocess.STDOUT, start_new_session=True
                )
                processes.append(process)
            deadline = time.monotonic() + 90
            for path, process in zip(paths, processes, strict=True):
                while True:
                    content = (path.parent / "servers.log").read_text()
                    api = re.search(r"API: (http://127\.0\.0\.1:\d+)", content)
                    web = re.search(r"Web: (http://127\.0\.0\.1:\d+)", content)
                    if api and web:
                        break
                    if process.poll() is not None or time.monotonic() > deadline:
                        print(content)
                        raise RuntimeError("server startup failed")
                    time.sleep(0.25)
                with urllib.request.urlopen(api[1] + "/health", timeout=10) as response:
                    assert response.status == 200
                with urllib.request.urlopen(web[1], timeout=45) as response:
                    assert response.status == 200
                try:
                    urllib.request.urlopen(web[1] + "/api/v1/me", timeout=15)
                    raise AssertionError("unauthenticated proxy must reject access")
                except urllib.error.HTTPError as error:
                    assert error.code == 401, error.code
                state = env.read_state(path)
                identity = env.identity(state)
                print(oidc_check.check_sign_in(web[1], identity["issuer"], "recruiter@acme.test", identity["password"]), flush=True)
                print(
                    oidc_check.check_platform_sign_in(
                        web[1], identity["issuer"], env.PLATFORM_EMAIL, identity["password"], lambda: env.totp(identity["otp_secret"])
                    ),
                    flush=True,
                )
                print(
                    oidc_check.check_platform_reauthentication(
                        web[1], identity["issuer"], env.PLATFORM_EMAIL, identity["password"], lambda: env.totp(identity["otp_secret"])
                    ),
                    flush=True,
                )
                servers.append({"api": api[1], "web": web[1]})
            assert len({url for pair in servers for url in pair.values()}) == 4
        print(
            json.dumps(
                {
                    "projects": [s["project"] for s in states],
                    "endpoints": endpoints,
                    "servers": servers,
                    "result": "two concurrent environments healthy, ports disjoint" + (", real Keycloak sign-in verified in both" if args.servers else ""),
                },
                indent=2,
            )
        )
    finally:
        for process in processes:
            if process.poll() is None:
                process.send_signal(signal.SIGINT)
                process.wait(timeout=30)
        for output in logs:
            output.close()
        for path in paths:
            if path.exists():
                state = env.read_state(path)
                env.stop(state, True)
                env.remove_temporary(state)

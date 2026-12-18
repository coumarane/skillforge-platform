"""Foreground process owner: Ctrl-C terminates only these child processes."""

import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB_SKIP = {".next", "tsconfig.tsbuildinfo"}


def prepare_web_copy(project):
    """Give each environment a private copy of apps/web.

    Next rewrites next-env.d.ts/tsconfig.json at startup and holds one dev lock per
    directory, so concurrent environments cannot share apps/web. Symlinked source
    directories make the Next 16 dev server hang, so the copy is real: a
    copy-on-write clone where the filesystem supports it. It is refreshed on every
    start; restart the server to pick up source edits.
    """
    if not project or "/" in project or project.startswith("."):
        raise ValueError("unsafe environment project name")
    web_dir = ROOT / ".local" / project / "web"
    if web_dir.exists():
        shutil.rmtree(web_dir)
    web_dir.mkdir(parents=True)
    clone = ["cp", "-c", "-R"] if sys.platform == "darwin" else ["cp", "-R", "--reflink=auto"]
    sources = [str(p) for p in sorted((ROOT / "apps/web").iterdir()) if p.name not in WEB_SKIP]
    subprocess.run([*clone, *sources, str(web_dir)], check=True)
    return web_dir


def serve(state, endpoints):
    env = os.environ.copy()
    config = json.loads(Path(state["compose"]).read_text())["services"]["postgres"]["environment"]
    address = endpoints["postgres:5432"]
    env.update(
        MIGRATION_DATABASE_URL=f"postgresql+psycopg://skillforge:{config['POSTGRES_PASSWORD']}@{address}/{config['POSTGRES_DB']}",
        DATABASE_URL=f"postgresql+psycopg://skillforge_app:skillforge_app@{address}/{config['POSTGRES_DB']}",
        REDIS_URL="redis://" + endpoints["valkey:6379"] + "/0",
        SKILLFORGE_EXECUTION_ENABLED="false",
        TMPDIR=state["temporary"],
    )
    python = ROOT / "apps/api/.venv/bin/python"
    subprocess.run(
        [str(python), "-m", "alembic", "upgrade", "head"],
        cwd=ROOT / "apps/api",
        env=env,
        check=True,
    )
    # Keep the bound descriptor open through spawn; there is no allocate/rebind race.
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        api_url = f"http://127.0.0.1:{listener.getsockname()[1]}"
        env["SKILLFORGE_API_URL"] = api_url
        web_dir = prepare_web_copy(state["project"])
        env["SKILLFORGE_WORKSPACE_ROOT"] = str(web_dir)
        api = subprocess.Popen(
            [
                str(python),
                "-m",
                "uvicorn",
                "skillforge.main:app",
                "--fd",
                str(listener.fileno()),
            ],
            cwd=ROOT / "apps/api",
            env=env,
            pass_fds=(listener.fileno(),),
        )
        web = None
        try:
            web = subprocess.Popen(
                ["node", str(ROOT / "scripts/dev/web-server.cjs")],
                cwd=web_dir,
                env=env,
            )
            print("API: " + api_url, flush=True)
            while api.poll() is None and web.poll() is None:
                time.sleep(0.5)
            raise RuntimeError("a development server exited")
        except KeyboardInterrupt:
            pass
        finally:
            for process in [web, api]:
                if process is not None and process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=10)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()


if __name__ == "__main__":
    import environment

    state = environment.read_state(Path(sys.argv[1]))
    serve(state, environment.endpoints(state))
